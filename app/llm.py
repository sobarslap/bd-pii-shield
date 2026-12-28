"""The model the shield talks to.

Tests and GitHub Actions use the fake model, so they cost nothing and need no
key. A real local model through Ollama comes later; nothing here reaches the
internet yet.
"""


class FakeModel:
    """Repeats the prompt back.

    That is exactly what we want for a test: whatever tokens the model echoes
    must come back to the customer as real values, so this proves the masking
    and the restoring both work without paying anyone.
    """

    name = "fake"

    def reply(self, prompt: str) -> str:
        return f"Noted: {prompt}"
