# AI judgement: how this was built, what was checked, and where it was wrong

This project was built by an AI agent working with Vinay, not by Vinay typing every line. That is worth stating plainly, because the walkthrough will ask.

## Where AI helped

- **Writing the pipeline.** The cleaning rules, the twelve metric functions, the margin ladder, the experiment statistics and the dashboard were drafted by the agent, then run and re-run against the real data until the numbers were consistent.
- **Finding the traps.** The refund rows are stamped exactly six hours after the order they refund. Reading that from the data (a constant offset across all 10,128 refund rows) is what made it obvious that night/day had to come from the original order. Classifying refunds by their own timestamp would have labelled every refund as a day order and hidden the fact that night refunds run 2.72% against 1.81% for day.
- **Doing the arithmetic that prose hides.** Confidence intervals, the two-proportion test, the Welch comparisons, the novelty regression and the break-even volume are all computed, not estimated, and the documents are generated from those computed values.

## How it was checked

- **Two independent paths to the same numbers.** The twelve answers come from `metrics.py`; the margin tables come from `economics.py`. They were written separately and agree, which is why the experiment's orders-per-user figure and question 12 give the same 0.7467 against 0.6501.
- **Cross-checks that could have failed and did not.** Every order's city matches its store's city and its rider's city (0 mismatches in 316,981 delivered orders), so the city cleanup did not invent a city. The 917 rows flagged `is_test` are exactly the 917 rows whose customer id is not in `customers.csv`, two independent signals agreeing. Every one of the 10,128 refund rows links to a delivered order.
- **Tests.** 19 tests cover the cleaning rules (the 04:00 boundary, the 28 September boundary, the +05:30 conversion, the duplicate rule), the ladder arithmetic (net revenue minus every cost equals the contribution), and a full pipeline run on the committed sample.
- **The documents are generated.** ANSWERS.md, DATA_QUALITY.md, UNIT_ECONOMICS.md, EXPERIMENT.md and NIGHT_FORECAST.md are written by the pipeline from computed values, so a number cannot drift from the code that produced it. No figure in them was typed by hand.

## Where it was wrong

Four times, and each one is a lesson about trusting plausible output.

**1. It read the dataset URL wrong.** The brief was photographed, and the agent read the host as `d2ufis9ug2ki79.cloudfront.net`. That host does not exist: three independent DNS resolvers returned no address, and a proxy fetch failed to resolve it. The real host is `d2ufls9ug2ki79` (an L, not an I), which was visible in the portal page's own image URLs. A hostname read from a photograph is a hypothesis, not a fact, and one failed download should send you looking for a second source rather than retrying the same string.

**2. It divided by the wrong denominator in the experiment, and the answer looked reasonable.** The first version of the readout built per-user arrays indexed on all 42,000 assigned customers for each arm, so customers from the other arm counted as zeros. It reported 0.375 against 0.323 night orders per user, a 15.9% lift. The correct figures are 0.747 against 0.650, a 14.85% lift. Both look like plausible business numbers. What caught it was question 12 computing the same quantity a different way and disagreeing.

**3. The same bug produced a sentence that made no sense.** The margin readout said "margin per user rises by ₹-6.08". A negative number described as a rise should stop a reader, and it did. Fixed to ₹27.82 against ₹40.30, a fall of ₹12.48.

**4. It overstated the break-even volume.** The first draft said the night operation needed "about 144% more volume" to cover its store cost. It needs 1.44 times the volume, which is 44% more. The formula was right and the sentence was wrong, which is the harder kind of error to catch, because the code was never the problem.

## What that means for this submission

The numbers are reproducible: `python -m zippto.pipeline --download` regenerates every document from the raw file. The judgement calls are written down in ANSWERS.md rather than buried. Where the data cannot answer a question (whether night customers would churn if a city's night service stopped, what a night customer is worth after eight weeks), the documents say so instead of filling the gap with a guess.
