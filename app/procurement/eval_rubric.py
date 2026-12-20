"""Shared label vocabulary for procurement human and judge annotations."""

LABEL_COLUMNS = (
    "correctness",
    "hallucination",
    "constraint_adherence",
    "task_success",
)

LABEL_VALUES = {
    "correctness": {"correct", "incorrect", "uncertain"},
    "hallucination": {"present", "absent", "uncertain"},
    "constraint_adherence": {"adherent", "violation", "uncertain"},
    "task_success": {"success", "failure", "uncertain"},
}
