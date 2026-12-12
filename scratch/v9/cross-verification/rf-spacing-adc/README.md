# RF receiver and ADC replay

Run `python3 replay.py` in this directory in a full checkout. It checks input hashes against the routed RX screen, reconstructs signed conversions from both saved traces and scores all eight switch paths over 240 periods. The archived decks refer to original simulation paths. Replay uses saved waveforms and requires no PDK.

Both tests use the maximum-corner RF and baseband loads and an ideal 40 MHz ADC clock. The contact test replaces ideal quadrature with the external LO path at TT and nominal package conditions. Each LO wire is represented by 22 fF. Distributed LO wiring, package variation and clock recovery are outside this test.

Both channels returned −20, −8, −8, −8 in each test. All eight contact paths missed the 0.50 V turn-off limit every period. Four conversions do not establish mixer operation or demodulation accuracy.
