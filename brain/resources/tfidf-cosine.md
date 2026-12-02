---
title: TF-IDF and cosine similarity for YouTube metadata
type: research
date: 2026-11-18
author: SS
tags: [similarity, tfidf, ranking]
requirements: [CON-4, FR-1.3, FR-2.4, FR-3.2]
sources: ["https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfTransformer.html"]
---

## Summary

- Count each term's occurrences after normalising and tokenising the metadata. The project uses raw term frequency.
- Fit inverse document frequency (IDF) on the seed and candidate documents together for each request. A term's document frequency counts documents containing it, regardless of repeated occurrences within a document.
- Multiply each term count by its IDF weight, then divide each nonzero vector by its Euclidean norm.
- Compare the normalised vectors with a dot product. Every shared term contributes the product of its two normalised weights, which can help explain a score.
- Sort top terms by descending weight, then alphabetically when weights tie.

## Key facts

- `idf(t) = ln((1 + N) / (1 + df(t))) + 1`, where `N` is the number of documents and `df(t)` is the number containing term `t`.
- `tfidf(t, d) = count(t, d) × idf(t)` and `cosine(a, b) = Σ a(t) × b(t)` for the L2-normalised vectors `a` and `b`.
- For a video, count title tokens three times and tags twice. Count tokens from the first 1,000 characters of the description and the chapter titles once.
- For a channel, count title tokens three times and keywords twice. Count description tokens and tokens from recent upload titles and tags once.

### Worked example

Take two tokenised documents, `matrix matrix eigenvalue` and `matrix vector`. The IDF of `matrix` is `1` because it appears in both documents. The other two terms have IDF `1 + ln(3/2) ≈ 1.405`.

In the term order `(matrix, eigenvalue, vector)`, the raw weighted vectors are `(2, 1.405, 0)` and `(1, 0, 1.405)`. Their cosine similarity is `2 / (√(4 + 1.405²) × √(1 + 1.405²)) ≈ 0.474`. The score comes entirely from the shared term `matrix`.

## Related

[[youtube-api-methods]] supplies the metadata used in the [project's scoring rules](../../docs/contracts.md#b9-algorithms-all-deterministic). [[0004-similarity-weights]]
