#!/bin/bash
cd /home/ubuntu/svalbard-coord/projects/programmable_transceiver_platform/integration/killers
python3 k11_backpower.py --chip wired --run /home/ubuntu/svalbard-coord/scratch/integration/v11-wired-vf --out /home/ubuntu/svalbard-coord/scratch/v11/k-wired/k11
