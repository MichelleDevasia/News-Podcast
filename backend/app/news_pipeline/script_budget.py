def word_budget(minutes, stories, requested_stories=None):
    words = minutes * 140
    intro = round(words * .08)
    outro = intro
    return {"target_words": words, "intro_words": intro, "outro_words": outro,
            "per_story_words": (words - intro - outro) // max(1, stories or requested_stories or 1)}
