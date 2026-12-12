# Third-party notices

Synomeans' own code is under the MIT License (see `LICENSE`). The Windows app also ships data and a model made by others, listed here with their licences.

| What | Where in this repository | Licence |
|---|---|---|
| WordNet 3.0 (Princeton University): meanings, examples and synonyms | `desktop/synomeans/data/lexicon.sqlite` | WordNet 3.0 licence (full text below) |
| Word frequencies from [wordfreq](https://github.com/rspeer/wordfreq) by Robyn Speer | the `freq` table in `desktop/synomeans/data/lexicon.sqlite` | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). That table is shared under the same licence. |
| Part-of-speech tagger weights from [NLTK](https://www.nltk.org/) (averaged perceptron) | `desktop/synomeans/data/tagger.json.gz` | [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0) |
| [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) sentence model (int8 ONNX), by the sentence-transformers team | `desktop/synomeans/data/model/` | [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0) |

The data files are rebuilt from these sources with `desktop/tools/build_data.py`.

At run time the app also uses open-source Python libraries installed by the installer (PySide6 / Qt under LGPLv3, NumPy, ONNX Runtime, comtypes, Pillow and the Anthropic SDK), each under its own licence. Online look-ups use the free [dictionaryapi.dev](https://dictionaryapi.dev) and [Datamuse](https://www.datamuse.com/api/) services.

## WordNet 3.0 licence

```
WordNet Release 3.0

This software and database is being provided to you, the LICENSEE, by
Princeton University under the following license.  By obtaining, using
and/or copying this software and database, you agree that you have
read, understood, and will comply with these terms and conditions.:

Permission to use, copy, modify and distribute this software and
database and its documentation for any purpose and without fee or
royalty is hereby granted, provided that you agree to comply with
the following copyright notice and statements, including the disclaimer,
and that the same appear on ALL copies of the software, database and
documentation, including modifications that you make for internal
use or for distribution.

WordNet 3.0 Copyright 2006 by Princeton University.  All rights reserved.

THIS SOFTWARE AND DATABASE IS PROVIDED "AS IS" AND PRINCETON
UNIVERSITY MAKES NO REPRESENTATIONS OR WARRANTIES, EXPRESS OR
IMPLIED.  BY WAY OF EXAMPLE, BUT NOT LIMITATION, PRINCETON
UNIVERSITY MAKES NO REPRESENTATIONS OR WARRANTIES OF MERCHANT-
ABILITY OR FITNESS FOR ANY PARTICULAR PURPOSE OR THAT THE USE
OF THE LICENSED SOFTWARE, DATABASE OR DOCUMENTATION WILL NOT
INFRINGE ANY THIRD PARTY PATENTS, COPYRIGHTS, TRADEMARKS OR
OTHER RIGHTS.

The name of Princeton University or Princeton may not be used in
advertising or publicity pertaining to distribution of the software
and/or database.  Title to copyright in this software, database and
any associated documentation shall at all times remain with
Princeton University and LICENSEE agrees to preserve same.
```
