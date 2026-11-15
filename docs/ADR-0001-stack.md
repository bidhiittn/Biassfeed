# ADR-0001: Stack
Status: accepted (M0). Python 3.12 core (engine, grading, validators, connectors); SQLite for the M0 stores
(same schemas port to PostgreSQL/TimescaleDB per spec file 02); pure-Python kernels first, C++23/pybind11 kernels
(rolling MAD, analog k-NN) only when profiling justifies them, behind the same interface. Pure functions + YAML config.
