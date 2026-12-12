# RF receive sweep on the spacing ECO

Run python3 replay.py in this directory to verify the ECO hashes,
decompress and authenticate the three archived waveforms, refit the I/Q
tones and compare the fit with an independent FFT. The diagnostic uses
an ideal 2.4 GHz LO at tt with max RC loads from the routed DEF.
The strongest 2 or 8 MHz product at −24 dBm per tone is 2.77 dB worse
than v8. The fundamental also rises by 22.88 dB at that input.
The raw products include background. Their slopes do not establish IIP3.
