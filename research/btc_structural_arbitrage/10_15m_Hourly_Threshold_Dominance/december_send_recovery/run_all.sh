#!/bin/bash
cd "$(dirname "$0")" || exit 1
for b in "$@"; do for clock in event send; do for ms in 0 1 5 10 25 50; do echo "$b $clock $ms primary"; done; for ms in 0 10 25; do echo "$b $clock $ms full"; done; done; done | xargs -P5 -n4 sh -c 'cd "$0"; if [ "$3" = primary ]; then ../replay "$2" "$1" 250 .02 .5 > ${1}_${2}_primary.csv; else ../replay "$2" "$1" 250 0 1 > ${1}_${2}_full.csv; fi'
