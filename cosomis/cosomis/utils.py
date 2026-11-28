"""Helpers shared by templates."""
import re


def structure_the_words(word):
    """'populationMen' -> 'Population men' (labels built from form field names)."""
    return (" ").join(re.findall(r'[A-Z][^A-Z]*|[^A-Z]+', word)).lower().capitalize()
