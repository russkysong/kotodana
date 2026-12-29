# Kotodana

Kotodana (ことだな) is a website for reading Japanese classics with furigana. Tap a word to see its reading and its Korean meaning.

**Read here: https://kotodana.russkysong.com/**

<img src="docs/images/word-card.png" width="300" alt="The opening of I Am a Cat in vertical text with furigana. A card at the bottom shows the word 見当, its reading けんとう, two Korean meanings, and its level, N3.">

## What it is for

Kotodana is for Korean speakers learning Japanese who want to read whole books. Looking up every unknown word breaks up the reading, so the reading and meaning of each word are already on the page.

The shelf has eight books by four authors, all from [Aozora Bunko](https://www.aozora.gr.jp/):

| Author | Books |
| --- | --- |
| 夏目漱石 Natsume Sōseki | 吾輩は猫である, 坊っちゃん, こころ, 倫敦塔 |
| 芥川竜之介 Akutagawa Ryūnosuke | 羅生門, 藪の中 |
| 谷崎潤一郎 Tanizaki Jun'ichirō | 陰翳礼讃 |
| 岡倉天心 Okakura Tenshin (translated by 村岡博) | 茶の本 |

There is no account and nothing to install. You can:

- tap a word for its reading, meaning, part of speech and level
- show furigana on the hardest words only (the default), on more of them, or only when you hover or tap
- read the text in vertical columns, in light or dark colours
- listen to 吾輩は猫である, which has a recorded voice

![The shelf page, with drawn covers for 吾輩は猫である and 倫敦塔 and a short English description beside each.](docs/images/shelf.png)

## How a book becomes a page

Python scripts build every page ahead of time. The website is plain HTML files with no server program behind it.

1. **Text.** The script reads the book's file from Aozora Bunko and splits it into chapters, paragraphs and sentences. Kanji that Aozora Bunko shows only as pictures appear as ※.
2. **Words.** [SudachiPy](https://github.com/WorksApplications/SudachiPy) divides each sentence into words. Extra rules join pieces that belong together and separate pieces that do not. Across the eight books there are 145,439 words to tap, 19,520 of them different.
3. **Readings.** Where the book prints its own furigana, that reading is used. Other readings come from SudachiPy, with corrections for words whose reading depends on the sentence, such as 表, which can be おもて or ひょう.
4. **Meanings.** A note written for one place in one book comes first. After that the script looks in Kotodana's own word lists, and then in Korean entries made from open dictionaries.
5. **Page.** The script writes the finished page, including the word cards. A second script copies it to the website folder.

### Furigana levels

Each common word has a level from N5 (easiest) to N1 (hardest). Furigana starts on the hardest words only (N1–N2, and words with no level); in the settings you can show more of it (N1–N3, N1–N4) or turn automatic furigana off so it appears only when you hover or tap a word. Tapping a word always shows its reading.

### Where the meanings come from

About half of the word cards use a list of 5,167 common words. Their Korean meanings are Kotodana's own, based on JMdict's definitions and sentences from the books. Words that appear at least four times were then checked again against more sentences.

Most of the other cards were written while going through the eight books, for words whose meaning depends on the sentence. The remaining 3% come from JMdict and Japanese Wiktionary entries translated into Korean by machine.

### Read-aloud

吾輩は猫である has 6,452 recorded clips, one for each sentence. They were made ahead of time with VOICEVOX. The other books have no voice.

### What the checks prove

Automatic tests run on the finished pages. They fail if a word in a book has no meaning, or if a card differs from the last version that was read and accepted.

They do not prove that a meaning is right. A word can have a card with the wrong sense for its sentence, and old texts have many words with more than one reading.

If you find a mistake, such as a wrong reading or meaning, please [open an issue on GitHub](https://github.com/russkysong/kotodana/issues) with the book, the chapter and the word.

## Sources and licences

| What | Source | Licence |
| --- | --- | --- |
| Book texts | [Aozora Bunko](https://www.aozora.gr.jp/) | Public domain in Japan |
| Common word meanings | Written for Kotodana from [JMdict](https://www.edrdg.org/jmdict/j_jmdict.html) (EDRDG) | CC BY-SA 4.0 |
| Other dictionary meanings | JMdict (EDRDG) and [Japanese Wiktionary](https://ja.wiktionary.org/) | CC BY-SA 4.0 |
| Word levels | Jonathan Waller's JLPT lists (CC BY), through [yomitan-jlpt-vocab](https://github.com/stephenmk/yomitan-jlpt-vocab) | CC BY-SA 4.0 |
| Korean readings of kanji | [Unihan](https://www.unicode.org/charts/unihan.html) and [KANJIDIC2](https://www.edrdg.org/wiki/index.php/KANJIDIC_Project) (EDRDG) | Unicode License v3, CC BY-SA 4.0 |
| Voice | [VOICEVOX](https://voicevox.hiroshiba.jp/):青山龍星 | VOICEVOX terms |
| Code | This repository | [Apache 2.0](LICENSE) |

[NOTICE](NOTICE) lists the credit for each data file.

## Using it with your own text

You can also build a reader page on your own computer from a Japanese text you have. You need Python 3.12 or newer. [docs/setup.md](docs/setup.md) has the steps, the file format and the tests.
