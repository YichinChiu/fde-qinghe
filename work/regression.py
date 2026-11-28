"""HQ sets under the W06 policy vs the W05 result of the same request, and scoped results as subsets."""
import json, sys
from pathlib import Path
sys.path.insert(0, 'platform')
from fde_product.w06.runtime import SecureMemberService
E = Path('artifacts/w06/evidence'); out = {'basis': None, 'cases': []}
# W05 baseline: the W05 submission's own cohort evidence for the main case, if present; otherwise the W05 engineering on prepared-2
w05 = Path('../../w05-work/fde-student-w05-linkml-candidate-20261014.2')
sys.path.insert(0, str(w05 / 'platform'))
