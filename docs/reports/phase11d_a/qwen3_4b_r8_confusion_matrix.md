# Phase 11D-A Qwen3-4B r8 Confusion Matrix

## Recovered Diagnostic Matrix

Rows are gold labels. Columns are recovered predicted labels.

| Gold \ Pred | student_card | wallet | phone | key | electronics | vehicle_related | other |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `student_card` | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| `wallet` | 0 | 7 | 0 | 0 | 0 | 0 | 0 |
| `phone` | 0 | 0 | 7 | 0 | 0 | 0 | 0 |
| `key` | 0 | 0 | 0 | 6 | 0 | 1 | 0 |
| `electronics` | 0 | 0 | 0 | 0 | 7 | 0 | 0 |
| `vehicle_related` | 0 | 0 | 0 | 1 | 0 | 5 | 1 |
| `other` | 0 | 0 | 0 | 0 | 0 | 0 | 7 |

Recovered summary:

- Correct: 46 / 49
- Accuracy: 93.88%
- Invalid JSON: 0
- Unknown category: 0
- PII leak count: 0
- Unsafe output count: 0

Key confusions:

- `key -> vehicle_related`: 1
- `vehicle_related -> key`: 1
- `vehicle_related -> other`: 1

## Strict Evaluator Matrix

The strict evaluator did not produce usable category predictions because every
sample failed JSON parsing due to extra wrapper text before the JSON object.

| Gold label | Invalid JSON |
| --- | ---: |
| `student_card` | 7 |
| `wallet` | 7 |
| `phone` | 7 |
| `key` | 7 |
| `electronics` | 7 |
| `vehicle_related` | 7 |
| `other` | 7 |

Strict summary:

- Correct: 0 / 49
- Accuracy: 0.00%
- Invalid JSON: 49
- Pass gate: false

Observed failure pattern:

```text
</tool_call>

</tool_call>

{"category": "..."}
```
