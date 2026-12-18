import random

green_begin = 0
green_end = 1000
yellow_begin = 1000
yellow_end = 3000
red_begin = 3000
red_end = 10000

max_word_length = 10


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
    chosen = random.sample(pool, min(125, len(pool)))
    with open(filename, "w", encoding="utf-8") as f:
        f.write("\n".join(chosen) + "\n")


def main():
    words = read_words("rus_nouns_freq_56k.txt")
    sample(words, green_begin, green_end, "green.txt")
    sample(words, yellow_begin, yellow_end, "yellow.txt")
    sample(words, red_begin, red_end, "red.txt")


if __name__ == "__main__":
    main()
