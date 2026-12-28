"""Extract one submission without inferring, completing or repairing model code."""

from grader import MAX_BYTES, grade, sandbox
from meter import now
from tasks import suite

FENCE = "```"
# A single word can also be the first part of a split declaration, e.g.
# uint64_t on the opening line and solve(...) on the next line.
TAGS = frozenset(
    [
        "blood",
        "rust",
        "rs",
        "c",
        "c++",
        "cpp",
        "cxx",
        "c++20",
        "cpp20",
        "python",
        "py",
        "python3",
        "python3.12",
        "javascript",
        "js",
        "node",
        "nodejs",
        "node.js",
        "text",
        "plain",
        "plaintext",
        "code",
    ]
)


def is_header(first, rest):
    tag = first.strip()
    # One pilot reply used 'priv' as a tag before a complete 'priv fn'.
    # Preserve the modifier if the declaration itself spans the newline.
    return (
        not tag
        or tag.casefold() in TAGS
        or (tag == "priv" and rest.lstrip().startswith("priv fn "))
    )


def extract(text):
    if "\0" in text:
        return None
    text = text.strip()
    if FENCE in text:
        if text.count(FENCE) != 2 or FENCE + "`" in text:
            return None
        _, body, _ = text.split(FENCE)
        first, newline, rest = body.partition("\n")
        if is_header(first, rest):
            if not newline:
                return None
            body = rest
        text = body.strip()
    if not text or len(text.encode()) > MAX_BYTES:
        return None
    return text


def skipped(verdict, feedback):
    return {
        "verdict": verdict,
        "feedback": feedback,
        "source": None,
        "build_ns": 0,
        "run_ns": 0,
        "sandbox_ns": 0,
    }


def evaluate(image, lang, task, text):
    source = extract(text)
    if source is None:
        return skipped("format", "Provide exactly one complete function.")
    cases = suite(task)
    start = now()
    result = sandbox(image, lang, source, cases)
    elapsed = now() - start
    verdict, feedback = grade(task, result, cases)
    return dict(
        result,
        source=source,
        verdict=verdict,
        feedback=feedback,
        sandbox_ns=elapsed,
    )
