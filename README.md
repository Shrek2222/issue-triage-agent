# issue-triage-agent
Confusion matrix (rows = truth, columns = guess):
                                bug  feature_request         question            error
bug                               4                0                0                0
feature_request                   0                3                0                0
question                          1                0                1                0

Tokens: 12241 in + 1212 out | cost $0.0018 | 9s
Saved per-issue results to results\v1_dev_20261208_205721.jsonl
(.venv) PS C:\Users\shres\projects\issue-triage-agent> python run_eval.py
Prompt v1 | model claude-haiku-5-5 | 150 issues from 'dev'
Estimated cost: $0.032
Proceed? [y/N] y
  10/150 done, 9 correct (10s)
  20/150 done, 19 correct (21s)
  30/150 done, 29 correct (32s)
  40/150 done, 39 correct (43s)
  50/150 done, 49 correct (53s)
  60/150 done, 58 correct (65s)
  70/150 done, 68 correct (75s)
  80/150 done, 78 correct (85s)
  90/150 done, 88 correct (96s)
  100/150 done, 96 correct (107s)
  110/150 done, 99 correct (117s)
  120/150 done, 102 correct (128s)
  130/150 done, 103 correct (138s)
  140/150 done, 104 correct (148s)
  150/150 done, 106 correct (158s)

Accuracy: 106/150 = 70.7%

Confusion matrix (rows = truth, columns = guess):
                                bug  feature_request         question            error
bug                              49                1                0                0
feature_request                   3               47                0                0
question                         38                2               10                0

Tokens: 213868 in + 20791 out | cost $0.0318 | 158s
Saved per-issue results to results\v1_dev_20261208_210019.jsonl
(.venv) PS C:\Users\shres\projects\issue-triage-agent> 
