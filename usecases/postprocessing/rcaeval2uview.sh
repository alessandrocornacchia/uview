#!/bin/bash

## Convert RCAEval results to uView format

# ======= RE2 =======
# train ticket
python /home/cornaca/uview/usecases/postprocessing/rcaeval_to_uview_format.py \
~/RCAEval/data/RE2/RE2-TT \
~/RCAEval/data_per_service/RE2/RE2-TT -s 500

# online boutique
python /home/cornaca/uview/usecases/postprocessing/rcaeval_to_uview_format.py \
~/RCAEval/data/RE2/RE2-OB \
~/RCAEval/data_per_service/RE2/RE2-OB -s 500

# sock shop
python /home/cornaca/uview/usecases/postprocessing/rcaeval_to_uview_format.py \
~/RCAEval/data/RE2/RE2-SS \
~/RCAEval/data_per_service/RE2/RE2-SS -s 500