import java.io.IOException;
import java.lang.management.ManagementFactory;
import java.lang.management.MemoryPoolMXBean;
import java.lang.management.MemoryType;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.TreeSet;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import java.util.stream.Stream;

import org.eclipse.jdt.core.JavaCore;
import org.eclipse.jdt.core.ToolFactory;
import org.eclipse.jdt.core.compiler.IProblem;
import org.eclipse.jdt.core.compiler.IScanner;
import org.eclipse.jdt.core.compiler.ITerminalSymbols;
import org.eclipse.jdt.core.compiler.InvalidInputException;
import org.eclipse.jdt.core.dom.*;

/**
 * Method-level call graph of a Java source tree with Eclipse JDT batch binding resolution: no build, no library jars.
 *
 * Usage: java -cp <dir>:DesigniteJava.jar CallGraph --tree DIR [--sources LIST] (--all | --files LIST) --out FILE
 *   --sources LIST  every .java file (relative to DIR) that may serve as source; the caller applies its skip rules.
 *                   Without it, every .java file under DIR is a source.
 *   --all           parse every source file.   --files LIST   parse only these (the rest resolves lazily from the
 *                   source path).
 * Source roots: for each source file, its folder minus its package path; a file whose folder does not end in its
 * package path (templates such as `package ${packageName};`) is skipped and counted.
 * Output: one compact JSON object (see FIELDS below). Only calls into methods declared in the tree ("internal") become
 * edges; library and unresolved call sites are counted per source root.
 */
public class CallGraph {

    static final String VERSION = "callgraph 2";
    static final String METHOD_FIELDS = "key,file,start,end,flags,annotations,type_annotations,mapping,hash,type_var_params";
    static final String TYPE_FIELDS = "fqn,file,kind,super,interfaces,line,annotations,mapping_path";
    static final String EDGE_FIELDS = "caller,callee,line,dispatch,in_lambda";
    static final Pattern PACKAGE = Pattern.compile("(?m)^\\s*(?:@[\\w.]+(?:\\([^)]*\\))?\\s*)*package\\s+([^;\\s]+)\\s*;");
    static final Pattern JAVA_NAME = Pattern.compile("[A-Za-z_$][\\w$]*(\\.[A-Za-z_$][\\w$]*)*");
    static final Pattern COMMENTS = Pattern.compile("/\\*.*?\\*/|//[^\\n]*", Pattern.DOTALL);

    static Path tree;
    static String compliance;
    static final Map<String, MethodRow> methods = new LinkedHashMap<>();
    static final Map<String, TypeRow> types = new LinkedHashMap<>();
    static final List<EdgeRow> edges = new ArrayList<>();
    static final Map<String, String[]> calleeInfo = new HashMap<>();      // callee key -> {declaring type, top-level type, implicit kind or ""}
    static final Map<String, Map<String, Integer>> countsByRoot = new TreeMap<>();
    static final List<String> syntaxErrorFiles = new ArrayList<>();
    static final Set<String> sourceFiles = new HashSet<>();
    static List<String> roots = new ArrayList<>();
    static int declBindingNull;
    static final List<String> skippedExamples = new ArrayList<>();      // "reason: path", first 20
    static final Map<String, String> skipReason = new HashMap<>();       // rel path -> why it is not a source
    static final List<String[]> requestedSkipped = new ArrayList<>();    // --files entries that were not parsed: {path, reason}
    static final List<String> duplicateExamples = new ArrayList<>();    // "kind key: kept file / dropped file", first 20
    static int duplicateTypes, duplicateMethods;
    static final Map<String, String> localTypeKeys = new HashMap<>();   // binding key of an anonymous / local class -> stable key

    record MethodRow(String key, String file, int start, int end, List<String> flags, List<String> annos, List<String> typeAnnos,
                     String[] mapping, String hash, int typeVarParams) {}

    record TypeRow(String fqn, String file, String kind, String sup, List<String> ifs, int line, List<String> annos, String mappingPath) {}

    record EdgeRow(String caller, String callee, int line, String dispatch, boolean inLambda) {}

    public static void main(String[] args) {
        try {
            run(args);
        }
        catch (Throwable t) {
            System.err.println("ERROR: " + t.getClass().getSimpleName() + ": " + t.getMessage());
            System.exit(2);
        }
    }

    static void run(String[] args) throws Exception {
        Map<String, String> opt = parseArgs(args);
        tree = Paths.get(opt.get("--tree")).toAbsolutePath().normalize();
        List<String> sources = opt.containsKey("--sources") ? readList(opt.get("--sources")) : walkJavaFiles(tree);
        Map<String, Integer> skipped = new TreeMap<>();
        Map<String, String> rootOf = detectSourceRoots(sources, skipped);
        sourceFiles.addAll(rootOf.keySet());
        roots = new ArrayList<>(new TreeSet<>(rootOf.values()));
        List<String> requested = opt.containsKey("--all") ? new ArrayList<>(rootOf.keySet()) : readList(opt.get("--files"));
        List<String> parse = requested.stream().filter(rootOf::containsKey).sorted().collect(Collectors.toList());
        for (String r : requested) if (!rootOf.containsKey(r)) requestedSkipped.add(new String[] { r, skipReason.getOrDefault(r, "not in the source list") });
        compliance = JavaCore.latestSupportedJavaVersion();
        long t0 = System.currentTimeMillis();
        if (!parse.isEmpty()) parseAndCollect(parse, rootOf);
        long parseMs = System.currentTimeMillis() - t0;
        addRowsForCalleesWithoutDeclaration();
        String json = buildJson(opt.containsKey("--all") ? "all" : "files", parse.size(), skipped, parseMs);
        Files.writeString(Paths.get(opt.get("--out")), json, StandardCharsets.UTF_8);
    }

    static Map<String, String> parseArgs(String[] args) {
        Map<String, String> m = new HashMap<>();
        for (int i = 0; i < args.length; i++) {
            if (args[i].equals("--all")) m.put("--all", "");
            else m.put(args[i], args[++i]);
        }
        if (!m.containsKey("--tree") || !m.containsKey("--out") || (m.containsKey("--all") == m.containsKey("--files")))
            throw new IllegalArgumentException("usage: --tree DIR [--sources LIST] (--all | --files LIST) --out FILE");
        return m;
    }

    static List<String> readList(String file) throws IOException {
        return Files.readAllLines(Paths.get(file), StandardCharsets.UTF_8).stream().map(String::strip).filter(s -> !s.isEmpty())
                .collect(Collectors.toList());
    }

    static List<String> walkJavaFiles(Path dir) throws IOException {
        try (Stream<Path> s = Files.walk(dir)) {
            return s.filter(p -> p.toString().endsWith(".java")).map(p -> dir.relativize(p).toString()).sorted().collect(Collectors.toList());
        }
    }

    /** rel path -> absolute source root; files without a matching folder are counted in skipped. */
    static Map<String, String> detectSourceRoots(List<String> sources, Map<String, Integer> skipped) throws IOException {
        Map<String, String> out = new TreeMap<>();
        for (String rel : sources) {
            Path p = tree.resolve(rel);
            if (!Files.isRegularFile(p)) {
                skip(skipped, "missing", rel);
                continue;
            }
            String text = new String(Files.readAllBytes(p), StandardCharsets.UTF_8);
            String head = text.length() > 65536 ? text.substring(0, 65536) : text;
            Matcher m = PACKAGE.matcher(COMMENTS.matcher(head).replaceAll(" "));
            String pkg = m.find() ? m.group(1) : "";
            Path dir = p.getParent();
            if (text.isBlank()) {
                skip(skipped, "empty file", rel);
                continue;
            }
            if (!pkg.isEmpty() && !JAVA_NAME.matcher(pkg).matches()) {
                skip(skipped, "package is not a Java name (template)", rel);
                continue;
            }
            String pkgPath = pkg.replace('.', '/');
            if (pkg.isEmpty()) out.put(rel, dir.toString());
            else if (dir.toString().endsWith("/" + pkgPath)) out.put(rel, dir.toString().substring(0, dir.toString().length() - pkgPath.length() - 1));
            else skip(skipped, "package does not match folder", rel);
        }
        return out;
    }

    static void skip(Map<String, Integer> skipped, String reason, String rel) {
        skipped.merge(reason, 1, Integer::sum);
        skipReason.put(rel, reason);
        if (skippedExamples.size() < 20) skippedExamples.add(reason + ": " + rel);
    }

    static void recordDuplicate(String kind, String key, String kept, String dropped) {
        if (kind.equals("type")) duplicateTypes++;
        else duplicateMethods++;
        if (duplicateExamples.size() < 20) duplicateExamples.add(kind + " " + key + ": kept " + kept + ", dropped " + dropped);
    }

    static void parseAndCollect(List<String> parse, Map<String, String> rootOf) {
        ASTParser parser = ASTParser.newParser(AST.getJLSLatest());
        parser.setKind(ASTParser.K_COMPILATION_UNIT);
        parser.setResolveBindings(true);
        parser.setBindingsRecovery(true);
        parser.setStatementsRecovery(true);
        Map<String, String> opts = JavaCore.getOptions();
        JavaCore.setComplianceOptions(compliance, opts);
        opts.put(JavaCore.COMPILER_PB_ENABLE_PREVIEW_FEATURES, JavaCore.ENABLED);
        opts.put(JavaCore.COMPILER_PB_REPORT_PREVIEW_FEATURES, JavaCore.IGNORE);
        parser.setCompilerOptions(opts);
        String[] rootArr = roots.toArray(new String[0]);
        String[] rootEnc = new String[rootArr.length];
        Arrays.fill(rootEnc, "UTF-8");
        parser.setEnvironment(new String[0], rootArr, rootEnc, true);
        String[] paths = parse.stream().map(r -> tree.resolve(r).toString()).toArray(String[]::new);
        String[] enc = new String[paths.length];
        Arrays.fill(enc, "UTF-8");
        parser.createASTs(paths, enc, new String[0], new FileASTRequestor() {
            @Override
            public void acceptAST(String sourceFilePath, CompilationUnit cu) {
                String rel = tree.relativize(Paths.get(sourceFilePath)).toString();
                try {
                    collectUnit(rel, rootOf.get(rel), cu, new String(Files.readAllBytes(Paths.get(sourceFilePath)), StandardCharsets.UTF_8));
                }
                catch (IOException e) {
                    throw new RuntimeException(e);
                }
            }
        }, null);
    }

    static void collectUnit(String rel, String root, CompilationUnit cu, String source) {
        for (IProblem p : cu.getProblems()) {
            if (p.isError() && (p.getID() & IProblem.Syntax) != 0) {
                syntaxErrorFiles.add(rel);
                break;
            }
        }
        cu.accept(new Collector(rel, tree.relativize(Paths.get(root)).toString(), cu, source));
    }

    /** Callees that are internal but have no declaration among the parsed files: implicit members get a row flagged
     * implicit; anything else (declared in a file that was not parsed in --files mode) gets a row flagged unparsed. */
    static void addRowsForCalleesWithoutDeclaration() {
        for (EdgeRow e : edges) {
            if (methods.containsKey(e.callee())) continue;
            String[] info = calleeInfo.get(e.callee());
            List<String> flags = info[2].isEmpty() ? List.of("unparsed") : List.of("implicit", info[2]);
            TypeRow declaring = types.get(info[0]);
            String file = declaring != null ? declaring.file() : fileOfTopLevelType(info[1]);
            int line = declaring != null ? declaring.line() : 0;
            methods.put(e.callee(), new MethodRow(e.callee(), file, line, line, flags, List.of(), List.of(), null, null, 0));
        }
    }

    // ---------------------------------------------------------------- naming

    /** Erased type name. A type missing from the class path (a library that is not there) has a FAKE qualified name in
     * JDT (the using file's package + simple name), so it is written package-free as "?Simple" and matches across
     * packages; an anonymous / local class gets the stable key registered when it was visited (see registerLocalType). */
    static String typeKey(ITypeBinding t) {
        if (t == null) return "?";
        if (t.isArray()) return typeKey(t.getElementType()) + "[]".repeat(t.getDimensions());
        ITypeBinding e = t.getErasure();
        if (e != null) t = e;
        if (t.isRecovered()) {
            String n = t.getName();
            int lt = n.indexOf('<');
            return "?" + (lt >= 0 ? n.substring(0, lt) : n);
        }
        if (t.isAnonymous() || t.isLocal()) {
            String stable = localTypeKeys.get(t.getKey());
            if (stable != null) return stable;
        }
        String qn = t.getQualifiedName();
        if (qn != null && !qn.isEmpty()) return qn;
        String b = t.getBinaryName();
        if (b != null && !b.isEmpty()) return b;
        return "?" + t.getKey();
    }

    static String methodKey(IMethodBinding m) {
        m = m.getMethodDeclaration();
        StringBuilder sb = new StringBuilder(typeKey(m.getDeclaringClass())).append('#');
        boolean ctor = m.isConstructor() || m.getName().equals("<factory>");     // <factory> = diamond `new X<>()`
        sb.append(ctor ? "<init>" : m.getName()).append('(');
        ITypeBinding[] ps = m.getParameterTypes();
        for (int i = 0; i < ps.length; i++) {
            if (i > 0) sb.append(',');
            sb.append(typeKey(ps[i]));
        }
        return sb.append(')').toString();
    }

    static int typeVarParamMask(IMethodBinding m) {
        int mask = 0;
        ITypeBinding[] ps = m.getMethodDeclaration().getParameterTypes();
        for (int i = 0; i < ps.length && i < 31; i++) {
            ITypeBinding p = ps[i].isArray() ? ps[i].getElementType() : ps[i];
            if (p.isTypeVariable()) mask |= 1 << i;
        }
        return mask;
    }

    /** Implicit member kind of a callee binding, or "" when the member is written in the source. */
    static String implicitKind(IMethodBinding decl) {
        ITypeBinding dc = decl.getDeclaringClass();
        if (dc.isAnonymous() && decl.isConstructor()) return "anonymous_ctor";
        if (decl.isDefaultConstructor()) return "default_ctor";
        if (decl.isSyntheticRecordMethod()) return "record_member";
        if (dc.isRecord() && decl.isCanonicalConstructor() && !decl.isCompactConstructor()) return "record_ctor";
        if (dc.isEnum() && decl.getName().equals("values") && decl.getParameterTypes().length == 0) return "enum_values";
        if (dc.isEnum() && decl.getName().equals("valueOf") && decl.getParameterTypes().length == 1
                && "java.lang.String".equals(typeKey(decl.getParameterTypes()[0]))) return "enum_valueOf";
        return "";
    }

    static String topLevelTypeKey(ITypeBinding t) {
        ITypeBinding top = t.getErasure();
        while (top.getDeclaringClass() != null) top = top.getDeclaringClass();
        return typeKey(top);
    }

    /** File of a top-level type: the parsed file that declares it, else <root>/<package path>/<Name>.java. */
    static String fileOfTopLevelType(String fqn) {
        TypeRow known = types.get(fqn);
        if (known != null) return known.file();
        String rel = fqn.replace('.', '/') + ".java";
        for (String r : roots) {
            String cand = tree.relativize(Paths.get(r).resolve(rel)).toString();
            if (sourceFiles.contains(cand)) return cand;
        }
        return "?";
    }

    static List<String> annotationNames(List<?> modifiers) {
        List<String> r = new ArrayList<>();
        for (Object o : modifiers) {
            if (o instanceof Annotation a) {
                String n = a.getTypeName().getFullyQualifiedName();
                r.add(n.substring(n.lastIndexOf('.') + 1));
            }
        }
        return r;
    }

    /** {verb, path} of the first *Mapping annotation, or null. path "?" = not a constant string. */
    static String[] mappingOf(List<?> modifiers) {
        for (Object o : modifiers) {
            if (!(o instanceof Annotation a)) continue;
            String n = a.getTypeName().getFullyQualifiedName();
            String simple = n.substring(n.lastIndexOf('.') + 1);
            if (!simple.endsWith("Mapping") || simple.length() <= "Mapping".length()) continue;
            String prefix = simple.substring(0, simple.length() - "Mapping".length());
            String verb = prefix.equals("Request") ? requestMethodOf(a) : prefix.toUpperCase();
            return new String[] { verb, mappingPathOf(a) };
        }
        return null;
    }

    static String requestMethodOf(Annotation a) {
        Expression e = memberValue(a, "method");
        if (e == null) return "ANY";
        List<String> verbs = new ArrayList<>();
        for (Expression x : expressionsOf(e)) {
            String s = x.toString();
            verbs.add(s.substring(s.lastIndexOf('.') + 1));
        }
        return String.join("|", verbs);
    }

    static String mappingPathOf(Annotation a) {
        Expression e = a instanceof SingleMemberAnnotation s ? s.getValue() : memberValue(a, "value");
        if (e == null) e = memberValue(a, "path");
        if (e == null) return "";
        List<Expression> xs = expressionsOf(e);
        if (xs.isEmpty()) return "";
        Object v = xs.get(0).resolveConstantExpressionValue();
        if (v instanceof String s) return s;
        if (xs.get(0) instanceof StringLiteral l) return l.getLiteralValue();
        return "?";
    }

    static Expression memberValue(Annotation a, String name) {
        if (!(a instanceof NormalAnnotation na)) return null;
        for (Object o : na.values()) {
            MemberValuePair p = (MemberValuePair) o;
            if (p.getName().getIdentifier().equals(name)) return p.getValue();
        }
        return null;
    }

    static List<Expression> expressionsOf(Expression e) {
        List<Expression> r = new ArrayList<>();
        if (e instanceof ArrayInitializer ai) for (Object o : ai.expressions()) r.add((Expression) o);
        else r.add(e);
        return r;
    }

    /** sha1 over the token stream of source[from, to): comments and whitespace are not tokens. */
    static String tokenHash(String source, int from, int to) {
        IScanner sc = ToolFactory.createScanner(false, false, false, compliance, compliance);
        sc.setSource(source.substring(from, to).toCharArray());
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-1");
            for (int tok = sc.getNextToken(); tok != ITerminalSymbols.TokenNameEOF; tok = sc.getNextToken()) {
                md.update(new String(sc.getCurrentTokenSource()).getBytes(StandardCharsets.UTF_8));
                md.update((byte) 0);
            }
            StringBuilder sb = new StringBuilder();
            for (byte b : md.digest()) sb.append(String.format("%02x", b));
            return sb.toString();
        }
        catch (InvalidInputException e) {
            return "invalid-input";
        }
        catch (Exception e) {
            throw new RuntimeException(e);
        }
    }

    // ---------------------------------------------------------------- visitor

    static class Collector extends ASTVisitor {

        final String file, root;
        final CompilationUnit cu;
        final String source;
        final Map<ASTNode, String> typeKeys = new IdentityHashMap<>();
        final Map<ASTNode, String> methodKeys = new IdentityHashMap<>();
        final Map<String, Integer> counts;

        Collector(String file, String root, CompilationUnit cu, String source) {
            super(false);
            this.file = file;
            this.root = root;
            this.cu = cu;
            this.source = source;
            this.counts = countsByRoot.computeIfAbsent(root, k -> new TreeMap<>());
            counts.merge("files", 1, Integer::sum);
        }

        int line(ASTNode n) {
            return cu.getLineNumber(n.getStartPosition());
        }

        // ----- declarations

        String keyOfTypeNode(ASTNode n) {
            return typeKeys.computeIfAbsent(n, k -> {
                ITypeBinding b = bindingOfTypeNode(k);
                if (b != null) return typeKey(b);
                String name = k instanceof AbstractTypeDeclaration t ? t.getName().getIdentifier() : "<anon@" + line(k) + ">";
                ASTNode enc = enclosingTypeNode(k.getParent());
                if (enc != null) return keyOfTypeNode(enc) + "." + name;
                PackageDeclaration p = cu.getPackage();
                return (p == null ? "" : p.getName().getFullyQualifiedName() + ".") + name;
            });
        }

        static ASTNode enclosingTypeNode(ASTNode n) {
            while (n != null && !(n instanceof AbstractTypeDeclaration) && !(n instanceof AnonymousClassDeclaration)) n = n.getParent();
            return n;
        }

        static ITypeBinding bindingOfTypeNode(ASTNode n) {
            if (n instanceof AnonymousClassDeclaration a) return a.resolveBinding();
            if (n instanceof AbstractTypeDeclaration t) return t.resolveBinding();
            return null;
        }

        void addType(ASTNode node, String kind, ITypeBinding b, List<?> modifiers) {
            String key = keyOfTypeNode(node);
            String sup = null;
            List<String> ifs = new ArrayList<>();
            if (b != null) {
                if (b.getSuperclass() != null) sup = typeKey(b.getSuperclass());
                for (ITypeBinding i : b.getInterfaces()) ifs.add(typeKey(i));
            }
            String[] mapping = mappingOf(modifiers);
            TypeRow old = types.putIfAbsent(key, new TypeRow(key, file, kind, sup, ifs, line(node), annotationNames(modifiers), mapping == null ? null : mapping[1]));
            if (old != null) recordDuplicate("type", key, old.file(), file);
        }

        @Override
        public boolean visit(TypeDeclaration n) {
            registerLocalType(n, n.resolveBinding());
            addType(n, n.isInterface() ? "interface" : "class", n.resolveBinding(), n.modifiers());
            return true;
        }

        @Override
        public boolean visit(EnumDeclaration n) {
            registerLocalType(n, n.resolveBinding());
            addType(n, "enum", n.resolveBinding(), n.modifiers());
            return true;
        }

        @Override
        public boolean visit(RecordDeclaration n) {
            registerLocalType(n, n.resolveBinding());
            addType(n, "record", n.resolveBinding(), n.modifiers());
            return true;
        }

        @Override
        public boolean visit(AnnotationTypeDeclaration n) {
            addType(n, "annotation", n.resolveBinding(), n.modifiers());
            return true;
        }

        @Override
        public boolean visit(AnonymousClassDeclaration n) {
            registerLocalType(n, n.resolveBinding());
            addType(n, "anonymous", n.resolveBinding(), List.of());
            return true;
        }

        final Map<String, Integer> localCounters = new HashMap<>();

        /** Anonymous and local classes are keyed by their enclosing member + their index inside it ("a.B.run()$anon1",
         * "a.B.run()$Helper"), not by javac's file-wide position ($1, $2): adding one in another member shifts nothing. */
        void registerLocalType(ASTNode node, ITypeBinding b) {
            if (b == null || !(b.isAnonymous() || b.isLocal()) || localTypeKeys.containsKey(b.getKey())) return;
            String member = enclosingMemberKey(node.getParent()).replace('#', '.');
            String name = b.isAnonymous() ? "anon" : b.getName();
            int k = localCounters.merge(member + "$" + name, 1, Integer::sum);
            String suffix = b.isAnonymous() ? "anon" + k : (k == 1 ? name : name + "~" + k);
            localTypeKeys.put(b.getKey(), member + "$" + suffix);
        }

        String enclosingMemberKey(ASTNode p) {
            for (; p != null; p = p.getParent()) {
                if (p instanceof MethodDeclaration m) return keyOfMethodNode(m);
                if (p instanceof Initializer i) return keyOfTypeNode(enclosingTypeNode(i.getParent())) + (Modifier.isStatic(i.getModifiers()) ? "#<clinit>()" : "#<fieldinit>()");
                if (p instanceof FieldDeclaration f) return keyOfTypeNode(enclosingTypeNode(f.getParent())) + (Modifier.isStatic(f.getModifiers()) ? "#<clinit>()" : "#<fieldinit>()");
                if (p instanceof EnumConstantDeclaration ec) return keyOfTypeNode(enclosingTypeNode(ec.getParent())) + "#" + ec.getName().getIdentifier();
                if (p instanceof AbstractTypeDeclaration || p instanceof AnonymousClassDeclaration) return keyOfTypeNode(p) + "#<fieldinit>()";
            }
            return "?";
        }

        String keyOfMethodNode(MethodDeclaration n) {
            return methodKeys.computeIfAbsent(n, k -> {
                IMethodBinding b = n.resolveBinding();
                if (b != null) return methodKey(b);
                declBindingNull++;
                StringBuilder sb = new StringBuilder(keyOfTypeNode(enclosingTypeNode(n.getParent()))).append('#');
                sb.append(n.isConstructor() ? "<init>" : n.getName().getIdentifier()).append('(');
                List<?> ps = n.parameters();
                for (int i = 0; i < ps.size(); i++) {
                    if (i > 0) sb.append(',');
                    sb.append(((SingleVariableDeclaration) ps.get(i)).getType().toString());
                }
                return sb.append(")?").toString();
            });
        }

        @Override
        public boolean visit(MethodDeclaration n) {
            String key = keyOfMethodNode(n);
            ASTNode typeNode = enclosingTypeNode(n.getParent());
            List<String> typeAnnos = typeNode instanceof AbstractTypeDeclaration t ? annotationNames(t.modifiers()) : List.of();
            int from = n.getJavadoc() != null ? n.getJavadoc().getStartPosition() + n.getJavadoc().getLength() : n.getStartPosition();
            int to = n.getStartPosition() + n.getLength();
            int mods = n.getModifiers();
            List<String> flags = new ArrayList<>();
            if (Modifier.isStatic(mods)) flags.add("static");
            if (Modifier.isAbstract(mods) || n.getBody() == null) flags.add("abstract");
            if (Modifier.isPrivate(mods)) flags.add("private");
            if (n.isConstructor()) flags.add("ctor");
            if (n.resolveBinding() == null) flags.add("binding_null");
            IMethodBinding b = n.resolveBinding();
            MethodRow old = methods.putIfAbsent(key, new MethodRow(key, file, cu.getLineNumber(from + leadingWhitespace(from, to)), cu.getLineNumber(to - 1), flags,
                    annotationNames(n.modifiers()), typeAnnos, mappingOf(n.modifiers()), tokenHash(source, from, to),
                    b == null ? 0 : typeVarParamMask(b)));
            if (old != null) recordDuplicate("method", key, old.file() + ":" + old.start(), file + ":" + cu.getLineNumber(from));
            return true;
        }

        @Override
        public boolean visit(AnnotationTypeMemberDeclaration n) {
            IMethodBinding b = n.resolveBinding();
            ASTNode typeNode = enclosingTypeNode(n.getParent());
            String key = b != null ? methodKey(b) : keyOfTypeNode(typeNode) + "#" + n.getName().getIdentifier() + "()?";
            int from = n.getJavadoc() != null ? n.getJavadoc().getStartPosition() + n.getJavadoc().getLength() : n.getStartPosition();
            int to = n.getStartPosition() + n.getLength();
            methods.putIfAbsent(key, new MethodRow(key, file, cu.getLineNumber(from + leadingWhitespace(from, to)), cu.getLineNumber(to - 1),
                    List.of("abstract", "annotation_member"), annotationNames(n.modifiers()), annotationNames(((AbstractTypeDeclaration) typeNode).modifiers()),
                    null, tokenHash(source, from, to), 0));
            return true;
        }

        int leadingWhitespace(int from, int to) {
            int i = from;
            while (i < to && Character.isWhitespace(source.charAt(i))) i++;
            return i - from;
        }

        // ----- call sites

        @Override
        public boolean visit(MethodInvocation n) {
            Expression e = n.getExpression();
            addCallSite(n, "MI", n.getName(), n.getName().getIdentifier(), n.resolveMethodBinding(), e);
            return true;
        }

        @Override
        public boolean visit(SuperMethodInvocation n) {
            addCallSite(n, "SMI", n.getName(), n.getName().getIdentifier(), n.resolveMethodBinding(), null);
            return true;
        }

        @Override
        public boolean visit(ClassInstanceCreation n) {
            if (n.getAnonymousClassDeclaration() != null) registerLocalType(n.getAnonymousClassDeclaration(), n.getAnonymousClassDeclaration().resolveBinding());
            addCallSite(n, "CIC", n.getType(), "<init>", n.resolveConstructorBinding(), null);
            return true;
        }

        @Override
        public boolean visit(ConstructorInvocation n) {
            addCallSite(n, "CI", n, "<init>", n.resolveConstructorBinding(), null);
            return true;
        }

        @Override
        public boolean visit(SuperConstructorInvocation n) {
            addCallSite(n, "SCI", n, "<init>", n.resolveConstructorBinding(), null);
            return true;
        }

        @Override
        public boolean visit(ExpressionMethodReference n) {
            addCallSite(n, "EMR", n.getName(), n.getName().getIdentifier(), n.resolveMethodBinding(), n.getExpression());
            return true;
        }

        @Override
        public boolean visit(TypeMethodReference n) {
            addCallSite(n, "TMR", n.getName(), n.getName().getIdentifier(), n.resolveMethodBinding(), null);
            return true;
        }

        @Override
        public boolean visit(SuperMethodReference n) {
            addCallSite(n, "SMR", n.getName(), n.getName().getIdentifier(), n.resolveMethodBinding(), null);
            return true;
        }

        @Override
        public boolean visit(CreationReference n) {
            addCallSite(n, "CR", n.getType(), "<init>", n.resolveMethodBinding(), null);
            return true;
        }

        void addCallSite(ASTNode node, String nodeKind, ASTNode lineAnchor, String name, IMethodBinding binding, Expression receiver) {
            boolean inLambda = false;
            String caller = null;
            ASTNode callerType = null;
            boolean staticInit = false;
            for (ASTNode p = node.getParent(); p != null; p = p.getParent()) {
                if (p instanceof LambdaExpression) inLambda = true;
                else if (p instanceof MethodDeclaration m) {
                    caller = keyOfMethodNode(m);
                    callerType = enclosingTypeNode(m.getParent());
                    break;
                }
                else if (p instanceof Initializer i) {
                    staticInit = Modifier.isStatic(i.getModifiers());
                    callerType = enclosingTypeNode(i.getParent());
                    break;
                }
                else if (p instanceof FieldDeclaration f) {
                    staticInit = Modifier.isStatic(f.getModifiers());
                    callerType = enclosingTypeNode(f.getParent());
                    break;
                }
                else if (p instanceof EnumConstantDeclaration ec) {
                    staticInit = true;
                    callerType = enclosingTypeNode(ec.getParent());
                    break;
                }
                else if (p instanceof AbstractTypeDeclaration || p instanceof AnonymousClassDeclaration) {
                    callerType = p;
                    break;
                }
            }
            if (callerType == null) {
                counts.merge("no_enclosing_type", 1, Integer::sum);
                return;
            }
            if (caller == null) caller = addInitCaller(callerType, staticInit);
            if (binding == null) {
                counts.merge("unresolved_" + unresolvedReason(node, nodeKind, receiver, callerType), 1, Integer::sum);
                return;
            }
            IMethodBinding decl = binding.getMethodDeclaration();
            ITypeBinding dc = decl.getDeclaringClass();
            if (binding.isRecovered() || decl.isRecovered() || dc == null || dc.isRecovered()) {
                counts.merge("recovered", 1, Integer::sum);
                return;
            }
            if (!dc.getErasure().isFromSource()) {
                counts.merge("library", 1, Integer::sum);
                return;
            }
            counts.merge("internal", 1, Integer::sum);
            String callee = methodKey(decl);
            calleeInfo.computeIfAbsent(callee, k -> new String[] { typeKey(dc), topLevelTypeKey(dc), implicitKind(decl) });
            edges.add(new EdgeRow(caller, callee, line(lineAnchor), dispatchOf(nodeKind, decl, dc), inLambda));
        }

        String addInitCaller(ASTNode typeNode, boolean isStatic) {
            String key = keyOfTypeNode(typeNode) + (isStatic ? "#<clinit>()" : "#<fieldinit>()");
            int ln = line(typeNode);
            methods.putIfAbsent(key, new MethodRow(key, file, ln, ln, List.of("implicit", isStatic ? "clinit" : "fieldinit"), List.of(), List.of(),
                    null, null, 0));
            return key;
        }

        static String dispatchOf(String nodeKind, IMethodBinding decl, ITypeBinding dc) {
            if (nodeKind.endsWith("R")) return "methodref";
            if (nodeKind.equals("SMI") || nodeKind.equals("SCI")) return "super";
            if (nodeKind.equals("CIC") || nodeKind.equals("CI")) return "ctor";
            if (Modifier.isStatic(decl.getModifiers())) return "static";
            return dc.isInterface() ? "interface" : "virtual";
        }

        /** recv_missing = receiver type from a library that is not on the class path; recv_source / recv_jdk = the
         * receiver type is known (declared in the tree / in the JDK) but the call did not bind; no_recv = no receiver. */
        String unresolvedReason(ASTNode node, String nodeKind, Expression receiver, ASTNode callerType) {
            switch (nodeKind) {
                case "MI":
                    return receiver == null ? "no_recv" : classifyReceiver(receiver.resolveTypeBinding());
                case "EMR":
                    return classifyReceiver(receiver.resolveTypeBinding());
                case "CIC":
                    return classifyReceiver(((ClassInstanceCreation) node).getType().resolveBinding());
                case "CR":
                    return classifyReceiver(((CreationReference) node).getType().resolveBinding());
                case "TMR":
                    return classifyReceiver(((TypeMethodReference) node).getType().resolveBinding());
                case "CI":
                    return classifyReceiver(bindingOfTypeNode(callerType));
                default: {
                    ITypeBinding t = bindingOfTypeNode(callerType);
                    return t == null ? "recv_missing" : classifyReceiver(t.getSuperclass());
                }
            }
        }

        static String classifyReceiver(ITypeBinding t) {
            if (t == null || t.isRecovered()) return "recv_missing";
            if (t.isArray()) t = t.getElementType();
            ITypeBinding e = t.getErasure();
            if (e == null || e.isRecovered()) return "recv_missing";
            return e.isFromSource() ? "recv_source" : "recv_jdk";
        }
    }

    // ---------------------------------------------------------------- JSON output

    static String buildJson(String mode, int parsed, Map<String, Integer> skipped, long parseMs) {
        Map<String, Integer> ids = new HashMap<>();
        List<MethodRow> rows = new ArrayList<>(methods.values());
        for (int i = 0; i < rows.size(); i++) ids.put(rows.get(i).key(), i);
        StringBuilder sb = new StringBuilder(1 << 20);
        sb.append("{\"version\":").append(q(VERSION)).append(",\"mode\":").append(q(mode));
        sb.append(",\"jdt_compliance\":").append(q(compliance));
        sb.append(",\"method_fields\":").append(qList(Arrays.asList(METHOD_FIELDS.split(","))));
        sb.append(",\"type_fields\":").append(qList(Arrays.asList(TYPE_FIELDS.split(","))));
        sb.append(",\"edge_fields\":").append(qList(Arrays.asList(EDGE_FIELDS.split(","))));
        sb.append(",\"roots\":").append(qList(roots.stream().map(r -> tree.relativize(Paths.get(r)).toString()).collect(Collectors.toList())));
        sb.append(",\"methods\":[");
        for (int i = 0; i < rows.size(); i++) {
            MethodRow m = rows.get(i);
            if (i > 0) sb.append(',');
            sb.append('[').append(q(m.key())).append(',').append(q(m.file())).append(',').append(m.start()).append(',').append(m.end());
            sb.append(',').append(qList(m.flags())).append(',').append(qList(m.annos())).append(',').append(qList(m.typeAnnos()));
            sb.append(',').append(m.mapping() == null ? "null" : qList(Arrays.asList(m.mapping())));
            sb.append(',').append(m.hash() == null ? "null" : q(m.hash())).append(',').append(m.typeVarParams()).append(']');
        }
        sb.append("],\"types\":[");
        boolean first = true;
        for (TypeRow t : types.values()) {
            if (!first) sb.append(',');
            first = false;
            sb.append('[').append(q(t.fqn())).append(',').append(q(t.file())).append(',').append(q(t.kind())).append(',');
            sb.append(t.sup() == null ? "null" : q(t.sup())).append(',').append(qList(t.ifs())).append(',').append(t.line());
            sb.append(',').append(qList(t.annos())).append(',').append(t.mappingPath() == null ? "null" : q(t.mappingPath())).append(']');
        }
        sb.append("],\"edges\":[");
        for (int i = 0; i < edges.size(); i++) {
            EdgeRow e = edges.get(i);
            if (i > 0) sb.append(',');
            sb.append('[').append(ids.get(e.caller())).append(',').append(ids.get(e.callee())).append(',').append(e.line());
            sb.append(',').append(q(e.dispatch())).append(',').append(e.inLambda() ? 1 : 0).append(']');
        }
        long poolPeak = 0;
        for (MemoryPoolMXBean b : ManagementFactory.getMemoryPoolMXBeans()) if (b.getType() == MemoryType.HEAP) poolPeak += b.getPeakUsage().getUsed();
        sb.append("],\"counts\":{\"files_parsed\":").append(parsed).append(",\"source_files\":").append(sourceFiles.size());
        sb.append(",\"syntax_error_files\":").append(syntaxErrorFiles.size()).append(",\"syntax_error_examples\":");
        sb.append(qList(syntaxErrorFiles.stream().sorted().limit(20).collect(Collectors.toList())));
        sb.append(",\"declaration_binding_null\":").append(declBindingNull);
        sb.append(",\"skipped_examples\":").append(qList(skippedExamples));
        sb.append(",\"requested_skipped\":").append(requestedSkipped.stream().map(x -> qList(Arrays.asList(x))).collect(Collectors.joining(",", "[", "]")));
        sb.append(",\"duplicate_types_dropped\":").append(duplicateTypes).append(",\"duplicate_methods_dropped\":").append(duplicateMethods);
        sb.append(",\"duplicate_examples\":").append(qList(duplicateExamples));
        sb.append(",\"skipped\":").append(intMap(skipped));
        sb.append(",\"parse_ms\":").append(parseMs).append(",\"peak_heap_mb\":").append(poolPeak >> 20);
        sb.append(",\"call_sites_by_root\":{");
        first = true;
        for (Map.Entry<String, Map<String, Integer>> e : countsByRoot.entrySet()) {
            if (!first) sb.append(',');
            first = false;
            sb.append(q(e.getKey())).append(':').append(intMap(e.getValue()));
        }
        sb.append("}}}");
        return sb.toString();
    }

    static String intMap(Map<String, Integer> m) {
        return new TreeMap<>(m).entrySet().stream().map(e -> q(e.getKey()) + ":" + e.getValue()).collect(Collectors.joining(",", "{", "}"));
    }

    static String q(String s) {
        StringBuilder sb = new StringBuilder(s.length() + 2).append('"');
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '"' || c == '\\') sb.append('\\').append(c);
            else if (c < 0x20) sb.append(String.format("\\u%04x", (int) c));
            else sb.append(c);
        }
        return sb.append('"').toString();
    }

    static String qList(List<String> l) {
        return l.stream().map(CallGraph::q).collect(Collectors.joining(",", "[", "]"));
    }
}
