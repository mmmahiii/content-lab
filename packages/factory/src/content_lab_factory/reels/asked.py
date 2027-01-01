"""What the user typed in "What's it about?": how long it may be, and its short form."""

from __future__ import annotations

#: About a long paragraph. Kept in step with TOPIC_CHARS in apps/web/components/lab/topic-box.tsx.
TOPIC_CHARS = 1000
GIST_CHARS = 200


def gist(topic: str) -> str:
    """The start of a long brief, for code that matches on its words. Every extra word in a
    paragraph is another chance to match something the reel isn't about. Writers get it all."""

    if len(topic) <= GIST_CHARS:
        return topic
    return topic[: GIST_CHARS + 1].rsplit(None, 1)[0][:GIST_CHARS]
