"""The Reader: invoice text (PDF text layer or OCR) + Swiss QR-bill payload -> grounded extraction.

Modules: text (perception -> text), prompt (instructions + schema), lexicon (DE/FR/IT/EN labels),
amounts and identifiers (standards), rules (grounding), pipeline (Reader)."""

from .pipeline import Reader, Reading

__all__ = ["Reader", "Reading"]
