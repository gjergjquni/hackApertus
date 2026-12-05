#!/usr/bin/env bash
# Submit a CSV to the Kaggle competition through the REST API (www.kaggle.com; the token is injected by
# the environment's proxy or passed as KAGGLE_BEARER). Prints the submission ref, then waits for the score.
#   scripts/kaggle_submit.sh submission.csv "description"
set -euo pipefail
FILE=$1; DESC=$2; COMP=${COMPETITION:-hackapertus-artificialy}; AUTH="Authorization: Bearer ${KAGGLE_BEARER:-proxy-injected}"
R=$(curl -s -X POST -H "$AUTH" -H "Content-Type: application/json" https://www.kaggle.com/api/v1/blobs/upload \
  -d "{\"type\":1,\"name\":\"$(basename "$FILE")\",\"contentLength\":$(stat -c %s "$FILE"),\"lastModifiedEpochSeconds\":$(date +%s)}")
TOK=$(python3 -c "import sys,json;print(json.loads(sys.argv[1])['token'])" "$R")
URL=$(python3 -c "import sys,json;print(json.loads(sys.argv[1])['createUrl'])" "$R")
curl -s -o /dev/null -X PUT -H "Content-Type: text/csv" --data-binary @"$FILE" "$URL"
REF=$(curl -s -X POST -H "$AUTH" "https://www.kaggle.com/api/v1/competitions/submissions/submit/$COMP" \
  --form-string "blobFileTokens=$TOK" --form-string "submissionDescription=$DESC" | python3 -c "import sys,json;print(json.load(sys.stdin)['ref'])")
echo "ref=$REF"
until S=$(curl -s -H "$AUTH" "https://www.kaggle.com/api/v1/competitions/submissions/list/$COMP?page=1" | python3 -c "
import sys,json;s=[x for x in json.load(sys.stdin) if x.get('ref')==$REF][0];print(s.get('status'),s.get('publicScore'))
sys.exit(0 if str(s.get('status')).lower() in ('complete','error') else 1)"); do sleep 10; done
echo "$S"
