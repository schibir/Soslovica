import os
import random

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BUILD_DIR = os.path.join(BASE_DIR, "build")
SOURCE_FILE = os.path.join(BASE_DIR, "rus_nouns_freq_56k.txt")

green_begin = 0
green_end = 500
yellow_begin = 1000
yellow_end = 2000
red_begin = 3000
red_end = 4000

max_word_length = 10
cards_per_deck = 96


def read_words(filename):
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            with open(filename, "r", encoding=encoding) as f:
                return [line.strip() for line in f if line.strip()]
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("utf-8", b"", 0, 1, f"Cannot decode {filename}")


def sample(words, begin, end, filename):
    pool = words[begin:min(end, len(words))]
    pool = [word for word in pool if len(word) <= max_word_length]
    chosen = random.sample(pool, min(cards_per_deck, len(pool)))
    random_index = random.randrange(len(chosen))
    chosen[random_index] = "сословица"
    with open(os.path.join(BUILD_DIR, filename), "w", encoding="utf-8") as f:
        f.write("\n".join(chosen) + "\n")


def main():
    os.makedirs(BUILD_DIR, exist_ok=True)
    words = read_words(SOURCE_FILE)
    sample(words, green_begin, green_end, "green.txt")
    sample(words, yellow_begin, yellow_end, "yellow.txt")
    sample(words, red_begin, red_end, "red.txt")


if __name__ == "__main__":
    main()
