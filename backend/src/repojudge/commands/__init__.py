"""commands: application layer, one module per use case (analyze, drift, retro, robust, judge, selftest), each wiring
the feature modules together. Top layer: may import every module; nothing imports commands except cli.py."""
