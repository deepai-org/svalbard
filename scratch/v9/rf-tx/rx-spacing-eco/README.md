# RF receive sweep on the spacing ECO

Run python3 replay.py in this directory to verify the ECO hashes,
decompress and authenticate the three archived waveforms, refit the I/Q
tones and compare the fit with an independent FFT. The diagnostic uses
an ideal 2.4 GHz LO at tt with max RC loads from the routed DEF.
The strongest 2 or 8 MHz product at −24 dBm per tone is 2.77 dB worse
than v8. The fundamental also rises by 22.88 dB at that input.
The raw products include background. Their slopes do not establish IIP3.

Run `python3 ../check_mixed.py --archive .` here and compare stdout
with interaction.json. The seven controls consist of the idle case
and one single-tone run for each frequency and input level. Subtract
the two single-tone responses from the joint waveform and restore the
idle response before measuring 2 and 8 MHz products. This removes
the backgrounds present with only one tone. At −24 dBm per tone the
worst residual is −50.24 dBc, 26.92 dB above v8 at the same input.
The fundamental is also 22.88 dB higher. The observed slopes of
1.14–2.26 dB/dB do not support a cubic intercept estimate.
