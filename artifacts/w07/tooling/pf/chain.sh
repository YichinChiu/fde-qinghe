#!/usr/bin/env bash
# baseline（无 customer/w07/prompt.md）→ change-v1（只跑变更用例）→ v1（全量）；依次运行，prompt.md 只在基线期间移开
set -u
cd "$(dirname "$0")/../.."
mv customer/w07/prompt.md work/pf/prompt.md.hold
bash work/pf/run.sh baseline
mv work/pf/prompt.md.hold customer/w07/prompt.md
bash work/pf/run.sh change-v1 G-HV-01,G-HV-02,G-HV-03,G-HV-04,E-HV-01,E-HV-02
bash work/pf/run.sh v1
echo CHAIN_DONE
