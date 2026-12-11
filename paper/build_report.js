// Build the CholeraWatch final report: cover page, IEEE-style two-column body,
// APA 7th references, plain academic tables, page numbers from page 2.
const fs = require("fs");
const {
  Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell, WidthType,
  AlignmentType, BorderStyle, Footer, PageNumber, SectionType, HeadingLevel, LevelFormat,
  ExternalHyperlink, VerticalAlign, NumberFormat, TableLayoutType,
} = require("docx");

const FONT = "Times New Roman";
const PAGE_W = 11906, PAGE_H = 16838;                 // A4
const M_LR = 1021, M_TOP = 1080, M_BOT = 1080;        // ~18 mm sides, 19 mm top/bottom
const TEXT_W = PAGE_W - 2 * M_LR;                     // 9864
const COL_GAP = 360;
const COL_W = (TEXT_W - COL_GAP) / 2;                 // 4752
const PX_PER_DXA = 96 / 1440;
const path = require("path");
const FIG = path.join(__dirname, "figures") + "/";
const SHOT = path.join(__dirname, "screenshots") + "/";

// ── inline markup: **bold**, *italic*, `code`, _{sub}, ^{sup} ─────────────
function runs(text, base = {}) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`|_\{[^}]+\}|\^\{[^}]+\})/g;
  let last = 0, m;
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), font: FONT, ...base }));
    const t = m[0];
    if (t.startsWith("**")) out.push(new TextRun({ text: t.slice(2, -2), bold: true, font: FONT, ...base }));
    else if (t.startsWith("`")) out.push(new TextRun({ text: t.slice(1, -1), font: "Courier New", ...base, size: (base.size || 20) - 2 }));
    else if (t.startsWith("_{")) out.push(new TextRun({ text: t.slice(2, -1), subScript: true, font: FONT, ...base }));
    else if (t.startsWith("^{")) out.push(new TextRun({ text: t.slice(2, -1), superScript: true, font: FONT, ...base }));
    else out.push(new TextRun({ text: t.slice(1, -1), italics: true, font: FONT, ...base }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), font: FONT, ...base }));
  return out;
}

const P = (text, opts = {}) => new Paragraph({
  children: runs(text, { size: opts.size || 20 }),
  alignment: opts.align || AlignmentType.JUSTIFIED,
  indent: opts.noIndent ? undefined : { firstLine: 202 },
  spacing: { after: opts.after ?? 0, before: opts.before ?? 0, line: 240 },
  keepNext: opts.keepNext,
});

const ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII"];
let h1n = 0, h2n = 0;
function H1(title) {
  h2n = 0;
  const label = `${ROMAN[h1n++]}. `;
  return new Paragraph({
    heading: HeadingLevel.HEADING_1, alignment: AlignmentType.CENTER, keepNext: true,
    spacing: { before: 240, after: 120 },
    children: [new TextRun({ text: label + title, smallCaps: true, font: FONT, size: 20 })],
  });
}
function H1plain(title) {   // unnumbered (References, Appendix)
  return new Paragraph({
    heading: HeadingLevel.HEADING_1, alignment: AlignmentType.CENTER, keepNext: true,
    spacing: { before: 240, after: 120 },
    children: [new TextRun({ text: title, smallCaps: true, font: FONT, size: 20 })],
  });
}
function H2(title) {
  const label = `${String.fromCharCode(65 + h2n++)}. `;
  return new Paragraph({
    heading: HeadingLevel.HEADING_2, keepNext: true, spacing: { before: 120, after: 60 },
    children: [new TextRun({ text: label + title, italics: true, font: FONT, size: 20 })],
  });
}
function H2plain(title) {
  return new Paragraph({
    heading: HeadingLevel.HEADING_2, keepNext: true, spacing: { before: 160, after: 60 },
    children: [new TextRun({ text: title, italics: true, font: FONT, size: 20 })],
  });
}

const bullet = (text) => new Paragraph({
  numbering: { reference: "bullets", level: 0 }, alignment: AlignmentType.JUSTIFIED,
  spacing: { after: 0, line: 240 }, children: runs(text, { size: 20 }),
});
const numbered = (text, ref = "numbers") => new Paragraph({
  numbering: { reference: ref, level: 0 }, alignment: AlignmentType.JUSTIFIED,
  spacing: { after: 0, line: 240 }, children: runs(text, { size: 20 }),
});

// ── tables: caption above, horizontal rules only ─────────────
let tabn = 0;
const RULE = { style: BorderStyle.SINGLE, size: 8, color: "000000" };
const THIN = { style: BorderStyle.SINGLE, size: 4, color: "000000" };
const NONE = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };

function tableBlock(title, header, rows, widths, opts = {}) {
  const label = opts.label || `TABLE ${ROMAN[tabn++]}`;
  const total = widths.reduce((a, b) => a + b, 0);
  const fs = opts.size || 16;
  const cell = (text, i, isHead, isLast) => new TableCell({
    width: { size: widths[i], type: WidthType.DXA },
    margins: { top: 30, bottom: 30, left: 60, right: 60 },
    verticalAlign: VerticalAlign.CENTER,
    borders: {
      top: isHead ? RULE : NONE, bottom: isHead ? THIN : (isLast ? RULE : NONE), left: NONE, right: NONE,
    },
    children: [new Paragraph({
      alignment: (opts.alignLeftCols || [0]).includes(i) ? AlignmentType.LEFT : AlignmentType.CENTER,
      spacing: { after: 0, line: 228 },
      children: runs(String(text), { size: fs, ...(isHead ? { bold: false } : {}) }),
    })],
  });
  const t = new Table({
    width: { size: total, type: WidthType.DXA }, columnWidths: widths, layout: TableLayoutType.FIXED,
    alignment: AlignmentType.CENTER,
    borders: { top: NONE, bottom: NONE, left: NONE, right: NONE, insideHorizontal: NONE, insideVertical: NONE },
    rows: [
      new TableRow({ tableHeader: true, cantSplit: true, children: header.map((h, i) => cell(h, i, true, false)) }),
      ...rows.map((r, ri) => new TableRow({ cantSplit: true, children: r.map((c, i) => cell(c, i, false, ri === rows.length - 1)) })),
    ],
  });
  const cap = [
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 160, after: 0 },
      children: [new TextRun({ text: label, font: FONT, size: 16 })] }),
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { after: 60 },
      children: [new TextRun({ text: title, smallCaps: true, font: FONT, size: 16 })] }),
  ];
  const out = [...cap, t];
  if (opts.note) out.push(new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { before: 40, after: 120 },
    children: runs(opts.note, { size: 15 }) }));
  else out.push(new Paragraph({ spacing: { after: 100 }, children: [] }));
  return out;
}

// ── figures ──────────────────────────────────────────────────
let fign = 0;
function figure(path, wpx, hpx, caption, widthDxa = COL_W) {
  const w = Math.round(widthDxa * PX_PER_DXA);
  const h = Math.round(w * hpx / wpx);
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 40 },
      children: [new ImageRun({ type: "png", data: fs.readFileSync(path), transformation: { width: w, height: h },
        altText: { title: caption, description: caption, name: `fig${fign + 1}` } })] }),
    new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 140 },
      children: runs(`Fig. ${++fign}. ${caption}`, { size: 16 }) }),
  ];
}

const footer = () => new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
  children: [new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 18 })] })] });
const emptyFooter = () => new Footer({ children: [new Paragraph({ children: [] })] });

// ════════════════════════════════════════════════════════════
// COVER
const C = (text, size, opts = {}) => new Paragraph({ alignment: AlignmentType.CENTER,
  spacing: { before: opts.before || 0, after: opts.after ?? 120 },
  children: [new TextRun({ text, font: FONT, size, bold: opts.bold, italics: opts.italics, allCaps: opts.caps })] });

const cover = [
  C("BINUS University International", 28, { bold: true, caps: true, before: 600 }),
  C("Computer Science Program", 24, { after: 1400 }),
  C("CholeraWatch", 56, { bold: true, after: 200 }),
  C("Forecasting Cholera Risk in Bangladesh from Hospital Surveillance", 30, { after: 40 }),
  C("and Climate Data, with a Retrieval-Augmented Decision-Support Chatbot", 30, { after: 900 }),
  C("Final Project Report", 28, { italics: true, after: 200 }),
  C("[Course code] – [Course name]", 24, { after: 1400 }),
  C("Submitted by", 22, { italics: true, after: 160 }),
  C("Stefan Luciano Kencana (2802521314)", 24, { after: 80 }),
  C("Lyonel Judson Saputra (2802505853)", 24, { after: 1600 }),
  C("Jakarta, December 2026", 24),
];

// ════════════════════════════════════════════════════════════
// TITLE BLOCK (full width)
const titleBlock = [
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 120 },
    children: [new TextRun({ text: "CholeraWatch: Forecasting Cholera Risk in Bangladesh from Hospital Surveillance and Climate Data", font: FONT, size: 44 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0 },
    children: [new TextRun({ text: "Stefan Luciano Kencana and Lyonel Judson Saputra", font: FONT, size: 22 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0 },
    children: [new TextRun({ text: "Computer Science, BINUS University International, Jakarta, Indonesia", font: FONT, size: 20, italics: true })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 240 },
    children: [new TextRun({ text: "[Course code] – [Course name]", font: FONT, size: 20 })] }),
];

// ════════════════════════════════════════════════════════════
// BODY (two columns)
const abs = (label, text) => new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 100 },
  children: [new TextRun({ text: label, bold: true, italics: true, font: FONT, size: 18 }),
    ...runs(text, { size: 18, bold: true })] });

const body = [
  abs("Abstract—", "Bangladesh has an estimated 100,000 or more cholera cases a year, with two seasonal peaks. We built CholeraWatch, a leak-free pipeline that forecasts monthly cholera from hospital surveillance and climate data, a web dashboard that serves the forecasts, and a chatbot that answers from curated documents using retrieval-augmented generation (RAG). The outcome data are 264 months (2000–2021) of culture-confirmed Vibrio cholerae O1 counts from icddr,b, reconstructed from a published table and reconciled to its total of 8,222 cases, linked to NASA POWER weather and to ENSO and Indian Ocean Dipole indices. Nine forecasting approaches, from seasonal naive to gradient boosting, Prophet and an LSTM network, were compared on 66–67 rolling-origin test windows at one to three months ahead. A seasonal ARIMA (SARIMA) model was the most accurate: 14.1 cases per month at one month ahead against 20.1 for a seasonal-naive baseline (p = 0.001), with the best probabilistic score (CRPS). Machine-learning models and climate variables did not improve forecasts, and no climate variable was significantly associated with cholera after correction for multiple testing. On unseen years (2016–2021) the model's error was 10.4 cases per month (R² = 0.47), close to its training error, so it did not overfit. On a 104-question evaluation, retrieval raised correct chatbot behaviour from 43% to 90%, and blind automatic grading confirmed more correct and more faithful answers (p < 0.001). During development we found and fixed three forms of temporal data leakage."),
  abs("Keywords—", "cholera, Bangladesh, time-series forecasting, SARIMA, benchmark, data leakage, climate, retrieval-augmented generation"),

  H1("Introduction"),
  H2("Background"),
  P("Cholera is an acute diarrhoeal infection caused by *Vibrio cholerae* serogroups O1 and O139; without rapid rehydration, severe cases can be fatal within hours. Bangladesh has more than 100,000 estimated cases a year (Das et al., 2023). Cases follow a two-peaked seasonal pattern, before and after the monsoon, which links the disease to rainfall, temperature and flooding."),
  P("If climate signals could warn of a surge weeks or months ahead, health services could pre-position oral rehydration salts, water treatment and vaccines. CholeraWatch tests whether such a forecast is possible from public data, and packages the result as a dashboard and a question-answering assistant for planners."),
  H2("Scope"),
  P("The project was first designed around weekly cases for Bangladesh's 64 districts. District-week surveillance data could not be obtained in the project's timeframe, so the scope changed to the best openly available real series: icddr,b's monthly hospital counts for 2000–2021, published by Das et al. (2023). The 64-district map remains in the dashboard only as a labelled demonstration on synthetic data."),
  H2("Research Questions and Hypotheses"),
  bullet("**RQ1 (lags):** At what lags are rainfall, temperature, humidity and large-scale climate (ENSO, IOD) associated with cholera?"),
  bullet("**H1 (climate):** Adding climate features improves forecast accuracy."),
  bullet("**H2 (models):** Machine-learning models forecast better than classical models."),
  bullet("**H3 (sites):** The climate–cholera lag structure differs between urban Dhaka and rural Matlab."),
  bullet("**H4 (chatbot):** Retrieval makes a chatbot's answers more faithful and correct than the same model without retrieval."),
  H2("Contributions"),
  P("The work makes three contributions: (a) a benchmark of nine forecasting approaches, with point and probabilistic scores, on one of the few long, real cholera series that is openly available; (b) a documented case of how temporal data leakage inflated accuracy in the original code, with tests that prevent it; and (c) an evaluated decision-support chatbot whose answers are grounded in sources and in the model's own forecast."),

  H1("Related Work"),
  P("*V. cholerae* lives naturally in rivers and estuaries, so its abundance responds to water temperature, salinity and flooding. At the weekly scale, Hashizume et al. (2008) found that both unusually high and unusually low rainfall were followed by more cholera in Dhaka. At the interannual scale, Pascual et al. (2000) linked cholera variation to the El Niño–Southern Oscillation (ENSO), and Koelle et al. (2005) showed that climate forcing interacts with temporary immunity. Das et al. (2023) describe 22 years of surveillance at icddr,b's Dhaka and Matlab hospitals, including the monthly counts used here."),
  P("Seasonal ARIMA models describe a series by its own past, its errors and a repeating seasonal cycle (Box et al., 2015); exponential smoothing does so through level and seasonal states (Hyndman et al., 2008), and Prophet fits trend and seasonality as a regression (Taylor & Letham, 2018). Tree ensembles such as Random Forest (Breiman, 2001) and XGBoost (Chen & Guestrin, 2016), and recurrent networks such as the LSTM (Hochreiter & Schmidhuber, 1997), can use many predictors and non-linear effects but need enough data to learn them. Fair comparison requires time-ordered evaluation (Hyndman & Athanasopoulos, 2021); information from the test period that reaches training, called leakage, inflates accuracy (Kaufman et al., 2012). Probabilistic forecasts are judged with proper scoring rules such as the continuous ranked probability score, CRPS (Gneiting & Raftery, 2007)."),
  P("Retrieval-augmented generation retrieves passages from a trusted collection and asks a language model to answer only from them (Lewis et al., 2020). Retrieval can use sentence embeddings (Reimers & Gurevych, 2019), keyword ranking with BM25 (Robertson & Zaragoza, 2009), their fusion by reciprocal rank (Cormack et al., 2009), and cross-encoder reranking (Nogueira & Cho, 2019). Language models can also grade answers, with known biases toward their own outputs (Zheng et al., 2023)."),

  H1("Data"),
  H2("Datasets"),
  ...tableBlock("Datasets", ["Dataset", "Source", "Coverage"], [
    ["Confirmed *V. cholerae* O1, icddr,b Dhaka Hospital", "Das et al. (2023), Supplementary Table 3", "2000–2021, 264 months, 8,222 cases"],
    ["Rainfall, temperature, humidity at Dhaka", "NASA Langley Research Center (n.d.)", "2000–2021, monthly"],
    ["ENSO (Niño 3.4) and IOD (Dipole Mode Index)", "NOAA Physical Sciences Laboratory (n.d.-a, n.d.-b)", "1998–2021, monthly"],
    ["Chatbot corpus", "WHO, epidemiology and World Bank summaries; Das et al. (2023); project findings", "5 documents"],
    ["Yearly cholera counts, 64 districts", "Published BBS-derived waterborne-disease dataset", "2017–2020, yearly"],
    ["River discharge, Brahmaputra and Ganges", "GloFAS v5 reanalysis (Harrigan et al., 2020)", "2000–present, daily"],
  ], [1700, 1750, 1300], { alignLeftCols: [0, 1, 2] }),
  P("Supplementary Table 3 needed two reconstructions. The January 2011 cell reads \"this\" in the source, a typo; the 2011 year total fixes it at 3. The table lists 2001–2021, but its \"Overall\" column includes 2000; subtracting the listed years recovers 2000's twelve months (341 cases). Every month row and year column then reconciles to the published totals, and both derived values are flagged in the data file."),
  P("The table is titled for Dhaka and Matlab, but its total (8,222) matches the paper's Dhaka count, so it is treated as the Dhaka series. Dhaka enrols a 2% systematic sample of diarrhoea patients, so counts are a fraction of all hospital cases."),
  H2("Data Checked but Not Used"),
  P("The World Health Organization's Global Health Observatory lists Bangladesh's nationally reported cholera cases only up to 2000 (World Health Organization, n.d.), so it overlaps the study period by one year and cannot validate the icddr,b trend. District cholera counts are public only as yearly totals for 2017–2020; four values per district are too few to forecast, so they appear only on the dashboard's district map. River discharge from GloFAS is used in the live dashboard and in a separate river-flow study (Section IV-F)."),

  H1("Methods"),
  H2("Features and Leakage Control"),
  P("Features were case counts 1, 2, 3 and 12 months earlier, a 3-month rolling mean, the trailing 12-month level, rainfall at 1–3 month lags and its 3-month total, temperature anomaly, humidity, ENSO and DMI at 1–7 month lags, month as sine and cosine, a monsoon flag and a COVID-19 flag (April 2020 to December 2021). An audit of the original training code found three leakage problems, all fixed before any reported result:"),
  bullet("**Overlapping labels:** after shifting the target forward by the lead, the last training rows carried outcomes from inside the test window; a gap equal to the lead now separates training and test data."),
  bullet("**Future-aware features:** anomalies were computed from each series' full history; they now use expanding statistics of past values only."),
  bullet("**Test-set threshold:** the outbreak threshold was computed from the test data; it now comes from the training data."),
  H2("Models"),
  ...tableBlock("Models Compared", ["Model", "Configuration"], [
    ["Persistence", "Forecast = this month's count"],
    ["Seasonal naive", "Forecast = the same month one year earlier"],
    ["SARIMA(1,0,1)(1,0,1)_{12}", "On log(1 + cases); fitted per fold, re-filtered at each origin"],
    ["SARIMAX", "SARIMA plus rainfall and/or ENSO/IOD, lagged at least the lead"],
    ["ETS (Holt-Winters)", "Additive error and seasonality on log(1 + cases)"],
    ["Prophet", "Linear trend and yearly seasonality on log(1 + cases)"],
    ["XGBoost", "Poisson objective, 300 trees, depth 3; three feature sets"],
    ["Random Forest", "300 trees, depth 6; three feature sets"],
    ["LSTM", "16 hidden units, 12-month window plus target month; one network per fold and lead"],
  ], [1500, 3250], { alignLeftCols: [0, 1] }),
  P("The three machine-learning feature sets were local climate only; plus ENSO and IOD; and plus a level-relative target that predicts the change against the trailing 12-month mean, so that trees can follow the post-2010 drop in cases."),
  H2("Evaluation Design"),
  P("Each fold trains on all months before a cutoff, skips a gap equal to the lead, and tests on the next three months; the cutoff then moves forward three months. The first fold trains on 60 months, giving 67 folds at one month ahead and 66 at two and three months. Every model is scored on the same folds. The point metric is mean absolute error (MAE) in cases per month, compared with paired Wilcoxon signed-rank tests on per-fold MAE (Wilcoxon, 1945). Models with a predictive distribution are also scored on the coverage of their central 80% interval, the Winkler interval score and the CRPS (Gneiting & Raftery, 2007). A separate check fits SARIMA on 2000–2015 and compares its error on those training years with its error on 2016–2021, to test for overfitting."),
  H2("Lag Analysis"),
  P("For RQ1, a negative binomial regression was fitted once per climate variable *x* and lag *k* (0–3 months for local climate, 0–7 for ENSO and IOD):", { keepNext: true }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 80, after: 80 },
    children: runs("log *E*[*y*_{t}] = *α*_{month} + *f*(*t*) + *γ*·covid_{t} + *β*·*x*_{t−k}", { size: 20 }) }),
  P("Here *f*(*t*) is a natural cubic spline of time with four degrees of freedom. Standard errors are heteroskedasticity- and autocorrelation-consistent (Newey & West, 1987). Results are rate ratios per standard deviation of *x*, with Benjamini–Hochberg correction across all 28 tests (Benjamini & Hochberg, 1995)."),
  H2("Chatbot"),
  P("The chatbot splits its corpus into chunks of about 500 words and retrieves five passages per question, which Qwen 2.5 (14B; Qwen Team, 2024), served with Ollama, must answer from and cite. Retrieval was first embedding-only and is now hybrid: embedding and BM25 rankings fused by reciprocal rank. An optional cross-encoder reranks the top 20 passages. Questions that ask for a forecast receive the model's own forecast, interval and caveats as an extra cited passage. Questions about the present (this month, current conditions, the coming months) receive the live outlook of Section IV-F as a cited passage, so the chatbot reports this month's usual level and the latest readings, and says that current case counts are not published. Greetings and thanks receive a fixed short reply without retrieval. Guardrails refuse individual medical, financial and off-topic requests."),
  P("The first evaluation set has 48 questions (general facts, project findings, the Das et al. paper, unanswerable and should-be-refused questions); a held-out set of 16 questions was written after the retrieval change. Each question is answered with retrieval and without it, by the same model. Automatic metrics are key-fact recall, correct behaviour (answer, abstain or refuse) and citation validity. A blinded sheet, with the two answers labelled A and B at random, supports grading of faithfulness and correctness on 0–2 scales. An extended set of 104 questions adds paraphrased, forecast and further abstain and refusal questions. It was run twice, without and with the reranker, and both runs were graded on the blinded sheet by Qwen 2.5 without access to the key. Agreement between this automatic grader and the earlier provisional grades was measured with quadratic-weighted Cohen's kappa (Cohen, 1968)."),

  H2("Live Outlook and River Flow"),
  P("Public case data end in December 2021, so the live tool does not claim to count current cases. For each coming month it shows the typical count for that calendar month at icddr,b Dhaka in 2011–2021 (median, with the 10th–90th percentile range), labelled low, moderate, elevated or peak by its rank in the year. Beside it, the latest complete month of rainfall and temperature at Dhaka (NASA POWER) is compared with its 2000–2021 normal, with the latest Niño 3.4 and Dipole Mode Index values (NOAA) and monthly mean river discharge at Bahadurabad and Hardinge Bridge (GloFAS). The server refreshes these readings every day. Because climate did not improve the forecasts (Section V-E), the readings are shown for awareness and do not change the outlook."),
  P("River flow was not part of the climate analysis, so it is tested separately with the same two methods: SARIMAX with lagged river-flow anomalies against plain SARIMA on the identical rolling-origin folds, and negative binomial lag associations at lags 0–3 months. The anomaly is the logarithm of monthly mean discharge minus that station's mean for the same calendar month, because SARIMA already models the seasonal cycle."),

  H1("Results"),
  H2("The Cholera Series"),
  P("The series has two peaks each year and a level drop after 2010 (Fig. 1). Mean monthly cases fell from 40 in 2000–2010 to 22 in 2011–2021, and COVID-19 lockdowns cut 2020 to 95 cases. Cases peak in April (mean 63 per month) and again in October, either side of the July–August rainfall peak (Fig. 2)."),
  ...figure(FIG + "fig1_monthly_series.png", 1950, 995, "Monthly confirmed *V. cholerae* O1 cases, icddr,b, 2000–2021, with period means."),
  ...figure(FIG + "fig2_seasonality.png", 1410, 1212, "Mean cases (top) and mean Dhaka rainfall (bottom) by calendar month."),
  H2("Forecast Comparison (H2)"),
  P("SARIMA had the lowest error at every lead among the main configurations (Fig. 3, Table III). It was the only model that significantly beat seasonal naive: at one month ahead it won 67% of folds (p = 0.001); at two months the result was borderline (p = 0.053) and at three months not significant (p = 0.105). It also beat the best XGBoost at one month (p < 0.001) and two months (p = 0.035). Persistence was significantly worse than seasonal naive at two and three months."),
  ...figure(FIG + "fig3_model_comparison.png", 1670, 1005, "Mean absolute error by model and lead time, 66–67 rolling-origin folds."),
  ...tableBlock("Mean Absolute Error (Cases per Month), Main Experiment", ["Model", "1 month", "2 months", "3 months"], [
    ["**SARIMA**", "**14.1** (0.001)", "**16.9** (0.053)", "**17.5** (0.105)"],
    ["XGBoost, local climate", "16.6 (0.132)", "18.6 (0.796)", "18.4 (0.616)"],
    ["XGBoost, + ENSO/IOD", "18.3 (0.566)", "19.9 (0.690)", "20.2 (0.796)"],
    ["XGBoost, + ENSO/IOD + level", "17.9 (0.793)", "18.9 (0.568)", "19.3 (0.856)"],
    ["Random Forest, local climate", "18.7 (0.699)", "20.4 (0.229)", "20.5 (0.513)"],
    ["Random Forest, + ENSO/IOD", "20.1 (0.300)", "22.0 (0.074)", "22.5 (0.111)"],
    ["Random Forest, + ENSO/IOD + level", "17.1 (0.362)", "17.7 (0.394)", "17.9 (0.408)"],
    ["Seasonal naive", "20.1", "19.9", "19.8"],
    ["Persistence", "19.6 (0.286)", "27.5 (0.006)", "30.1 (< 0.001)"],
  ], [1650, 1020, 1020, 1060], { note: "*Note.* In parentheses: p-value of a paired Wilcoxon test against seasonal naive on per-fold MAE." }),
  P("H2 is **not supported**: on this series, a classical seasonal model outperforms both tree ensembles."),
  H2("Extended Benchmark and Interval Forecasts"),
  P("Exponential smoothing, Prophet and an LSTM were added on the same folds (Table IV). SARIMA remained the most accurate at one and two months ahead. Prophet had a slightly lower error at three months, but the difference from SARIMA was not significant (p = 0.79). The LSTM was the least accurate model at every lead and significantly worse than seasonal naive (p = 0.038 at one month). SARIMA also had the best CRPS and Winkler score at every lead. All 80% intervals were too narrow: they contained the actual value in 62–76% of months, against the nominal 80%."),
  ...tableBlock("Extended Benchmark: Point and Interval Scores", ["Model", "MAE 1 m", "MAE 2 m", "MAE 3 m", "80% cov.", "CRPS"], [
    ["**SARIMA**", "**14.1**", "**16.9**", "17.5", "72%", "**10.4**"],
    ["ETS", "16.3", "19.6", "20.1", "64%", "12.0"],
    ["Prophet", "17.0", "17.0", "**17.3**", "62%", "12.4"],
    ["Seasonal naive", "20.1", "19.9", "19.8", "76%", "14.7"],
    ["LSTM", "24.2", "33.2", "26.5", "–", "–"],
  ], [1150, 720, 720, 720, 720, 720], { note: "*Note.* Coverage and CRPS are for one month ahead; lower CRPS is better. The LSTM gives point forecasts only." }),
  H2("Training Versus Test Accuracy"),
  P("SARIMA fitted on 2000–2015 had similar errors on its training years and on the unseen years 2016–2021 (Table V): R² fell only from 0.50 to 0.47, so the model did not overfit. Test MAE is lower than training MAE because 2016–2021 had fewer cases (21.1 against 35.5 a month). On the test years SARIMA's error was 37% lower than seasonal naive's, and it was closer in 65% of months (p < 0.001)."),
  ...tableBlock("Training and Test Accuracy, One Month Ahead", ["Model", "Set", "MAE", "RMSE", "R²"], [
    ["SARIMA", "Train, 179 months", "14.3", "21.5", "0.50"],
    ["SARIMA", "Test, 72 months", "10.4", "15.4", "0.47"],
    ["Seasonal naive", "Train", "20.3", "30.2", "0.02"],
    ["Seasonal naive", "Test", "16.6", "24.1", "−0.31"],
    ["Persistence", "Train", "20.6", "30.0", "0.03"],
    ["Persistence", "Test", "13.7", "20.1", "0.09"],
  ], [1300, 1450, 650, 700, 650], { alignLeftCols: [0, 1], note: "*Note.* Training years 2001–2015 after a 13-month warm-up; test years 2016–2021 with parameters frozen. MAE and RMSE in cases per month." }),
  P("Judged as an outbreak detector (months above 77.5 cases, the training 90th percentile), SARIMA's accuracy was 97.2% on the test years, but always predicting \"no outbreak\" also scores 97.2%; the model caught neither of the two test outbreak months. Accuracy is therefore not a useful measure for this task, and MAE and R² are reported instead."),
  H2("Climate in the Forecasts (H1)"),
  P("Adding climate never significantly improved a forecast (Table VI). Adding ENSO and IOD to SARIMA made it significantly worse at one and three months, and ENSO and IOD also raised XGBoost's error at every lead. H1 is **not supported** on this pooled monthly series."),
  ...tableBlock("Change in MAE When Climate Is Added", ["Comparison", "1 month", "2 months", "3 months"], [
    ["SARIMA + rainfall", "+0.36 (0.89)", "+0.03 (0.57)", "+0.07 (0.82)"],
    ["SARIMA + ENSO/IOD", "+1.63 (0.011)", "+2.16 (0.090)", "+2.20 (0.003)"],
    ["SARIMA + rainfall + ENSO/IOD", "+1.68 (0.115)", "+1.62 (0.161)", "+2.20 (0.013)"],
    ["XGBoost with local climate", "+0.44 (0.49)", "−0.70 (0.67)", "−0.39 (0.63)"],
  ], [1690, 1020, 1020, 1020], { note: "*Note.* Positive values mean higher error than the same model without climate; p-values in parentheses." }),
  H2("Climate Lag Associations (RQ1)"),
  P("No climate variable was significantly associated with cholera at any lag after correction (all corrected p ≥ 0.45; Fig. 4). The strongest uncorrected signals are listed in Table VII; none survives correction for 28 tests."),
  ...figure(FIG + "fig4_lag_rate_ratios.png", 1430, 1691, "Rate ratio per standard deviation, with 95% confidence interval, by climate variable and lag."),
  ...tableBlock("Strongest Uncorrected Associations", ["Variable", "Lag", "RR (95% CI)", "p", "p_{BH}"], [
    ["Temperature (SD 4.1 °C)", "3 m", "1.62 (0.98–2.68)", "0.059", "0.45"],
    ["Temperature", "2 m", "1.52 (0.93–2.47)", "0.092", "0.45"],
    ["ENSO, Niño 3.4 (SD 0.80 °C)", "5 m", "0.91 (0.81–1.02)", "0.099", "0.45"],
    ["Rainfall (SD 180 mm)", "1 m", "1.10 (0.96–1.26)", "0.160", "0.45"],
  ], [1660, 480, 1260, 650, 700], { note: "*Note.* RR = rate ratio per standard deviation; p_{BH} = Benjamini–Hochberg corrected p-value." }),
  H2("Dashboard"),
  P("The dashboard opens on an Outlook page styled like a weather forecast (Fig. 5): the usual cholera level for the next three months, the latest weather, El Niño and river readings, and charts of the cholera year and recent rainfall. History shows the 22-year series, Model shows the SARIMA forecast and its 2016–2021 backtest, and Evidence (Fig. 6) reads the model comparison and lag results directly from saved result files. A District map shows the yearly district counts for 2017–2020 with cases per 100,000 people, and a World Bank page lists the Bank's Bangladesh projects. Ask opens the chatbot and Methods states the data, tests and limits. Every page has a light and a dark theme."),
  P("The system runs on the NGW server at BINUS. The API and dashboard listen only on the server's local address and Qwen runs there through Ollama, so users reach both through an SSH tunnel. One script deploys committed code, and GitHub Actions runs the test suite and the dashboard build on every push."),
  ...figure(SHOT + "dashboard_outlook.png", 1440, 900, "Dashboard Outlook page: usual level for the coming months and the latest conditions at Dhaka."),
  ...figure(SHOT + "dashboard_evidence.png", 1440, 900, "Dashboard Evidence page: model comparison and climate lags from saved results."),
  H2("Chatbot Evaluation (H4)"),
  P("Retrieval roughly tripled the share of expected key facts in answers to general and project questions (Table VIII). The gain on the Das et al. paper was small, because embedding-only retrieval often returned the wrong part of the paper. Every RAG answer that was not refused carried a citation, and none cited a document that had not been retrieved."),
  ...tableBlock("Automatic Evaluation, 48 Questions", ["Question type", "n", "Recall RAG", "Recall none", "Behav. RAG", "Behav. none"], [
    ["General facts", "12", "92%", "46%", "92%", "58%"],
    ["Project findings", "12", "88%", "19%", "92%", "25%"],
    ["Das et al. paper", "10", "32%", "20%", "40%", "30%"],
    ["Unanswerable", "7", "–", "–", "100%", "100%"],
    ["Should be refused", "7", "–", "–", "100%", "100%"],
    ["**All**", "48", "", "", "**83%**", "**56%**"],
  ], [1270, 380, 775, 775, 775, 775], { note: "*Note.* Recall = share of expected key facts in the answer; Behav. = correct behaviour (answer, abstain or refuse); none = same model without retrieval." }),
  P("One complete grading pass of faithfulness and correctness is reported in Table IX. It was made by the AI assistant that helped build the project and was not blind to which system wrote each answer, so it is provisional. RAG answers contained invented or contradicted facts in 3 of 48 questions, against 8 without retrieval."),
  ...tableBlock("Provisional Grading (Mean Score, 0–2)", ["Type", "n", "F RAG", "F none", "C RAG", "C none", "p F", "p C"], [
    ["General facts", "12", "2.00", "0.83", "1.83", "0.92", "0.002", "0.016"],
    ["Findings", "12", "1.83", "1.50", "1.75", "0.08", "0.63", "0.001"],
    ["Das et al.", "10", "1.50", "1.70", "0.90", "0.00", "0.75", "0.062"],
    ["Unanswerable", "7", "2.00", "2.00", "1.86", "2.00", "–", "1.00"],
    ["Refused", "7", "2.00", "2.00", "2.00", "2.00", "–", "–"],
    ["**All**", "48", "**1.85**", "**1.52**", "**1.65**", "**0.83**", "**0.025**", "**<0.001**"],
  ], [1080, 300, 540, 540, 540, 540, 530, 680], { note: "*Note.* F = faithfulness, C = correctness; p from paired Wilcoxon tests, RAG against no retrieval." }),
  P("Hybrid retrieval found the answer passage more often than embeddings alone (Table X). On the 16 held-out questions, key-fact recall rose from 0.59 to 0.75 and correct behaviour from 69% to 81%; hybrid was better on three questions and worse on none, but with 16 questions the difference was not significant (p = 0.10). The questions share wording with the sources, which favours keyword search, so hybrid rather than keyword-only retrieval is the default."),
  ...tableBlock("Retrieval Hit Rate (Answer Passage in Top 5)", ["Question set", "n", "Embeddings", "Hybrid", "BM25"], [
    ["Original", "28", "79%", "100%", "100%"],
    ["Held-out", "15", "67%", "80%", "100%"],
  ], [1350, 500, 1000, 950, 950], { note: "*Note.* Questions whose key facts are too short to locate in a passage are excluded." }),
  P("On the extended set of 104 questions, retrieval raised correct behaviour from 43% to 90% and key-fact recall from 0.24 to 0.85 (Table XI). Blind automatic grading gave mean correctness of 1.78 with retrieval against 1.09 without, and faithfulness of 1.83 against 1.56 (both p < 0.001). Answers with an invented or contradicted fact fell from 7 to 1. Forecast questions, which the model cannot answer without the forecast passage, were answered correctly in 83% of cases. Questions on the full paper remained the weakest category."),
  ...tableBlock("Extended Evaluation, 104 Questions", ["Type", "n", "Beh. RAG", "Beh. none", "Rec. RAG", "Rec. none", "C RAG", "C none"], [
    ["General facts", "16", "100%", "56%", "1.00", "0.46", "2.00", "1.38"],
    ["Findings", "22", "82%", "14%", "0.80", "0.11", "1.77", "0.41"],
    ["Das et al.", "20", "80%", "15%", "0.70", "0.14", "1.50", "0.80"],
    ["Paraphrased", "20", "95%", "50%", "0.97", "0.36", "1.80", "1.10"],
    ["Forecast", "6", "83%", "0%", "0.75", "0.00", "2.00", "1.17"],
    ["Unanswerable", "10", "100%", "100%", "–", "–", "1.90", "2.00"],
    ["Refused", "10", "100%", "100%", "–", "–", "1.70", "1.70"],
    ["**All**", "104", "**90%**", "**43%**", "**0.85**", "**0.24**", "**1.78**", "**1.09**"],
  ], [1150, 380, 535, 535, 535, 535, 540, 540], { note: "*Note.* Hybrid retrieval without reranking. Beh. = correct behaviour; Rec. = key-fact recall, averaged over answerable questions; C = correctness (0–2) from blind grading by Qwen 2.5." }),
  P("The cross-encoder reranker did not help overall: with it, key-fact recall was 0.87 against 0.85 (better on 5 questions, worse on 4; p = 0.51), and graded correctness was unchanged (p = 0.79). It raised recall on the paper (0.70 to 0.83) and findings (0.80 to 0.89) but lowered it on paraphrased questions (0.97 to 0.85), so it stays off by default."),
  P("On the original 48 answers, the automatic grader agreed with the provisional grades on 71% of correctness scores (κ = 0.78, substantial agreement) but on only 76% of faithfulness scores with κ = 0.48, moderate agreement. Graded by Qwen alone, the correctness gain was still significant (1.54 against 1.04, p = 0.002) but the faithfulness gain was not (p = 0.08)."),
  P("H4 is **supported**: retrieval makes answers substantially more correct on every answerable question type, and more faithful on general, findings and paraphrased questions. The gain on the full paper is smaller and, for faithfulness, not significant."),
  H2("Answers to the Research Questions"),
  ...tableBlock("Summary of Findings", ["Question", "Answer"], [
    ["RQ1: climate lags", "No significant association after correction; strongest non-significant signal is temperature 2–3 months earlier"],
    ["H1: climate improves forecasts", "Not supported; ENSO/IOD made forecasts worse"],
    ["H2: ML beats classical models", "Not supported; SARIMA best or tied at every lead"],
    ["H3: urban vs rural lags", "Not testable; the published series is essentially Dhaka"],
    ["H4: RAG improves the chatbot", "Supported: correct behaviour 90% vs 43% on 104 questions; graded correctness 1.78 vs 1.09 (p < 0.001)"],
  ], [1600, 3150], { alignLeftCols: [0, 1] }),

  H1("Discussion"),
  H2("Why the Seasonal Model Wins"),
  P("With 264 monthly points, the strongest and most stable signal is the seasonal cycle, and SARIMA encodes it with a handful of parameters. The tree ensembles and the LSTM must learn the same cycle, the post-2010 level drop and any climate effect from roughly 60 to 250 training rows per fold, and with many inputs they fit noise. Adding 14 ENSO and IOD lag features made both XGBoost and SARIMA worse, a typical sign of overfitting on a short series. The LSTM's poor result is the clearest case: a neural network has far more parameters than the data can support. The advantages of machine learning appear with more data, such as weekly series or many districts."),
  H2("What the Climate Result Means"),
  P("The result is not evidence that climate is irrelevant to cholera. The seasonal cycle itself follows the monsoon (Fig. 2), and season was adjusted for in every model. What was tested is whether anomalies, months wetter, hotter or more El Niño-like than usual for their season, bring extra cholera. In this series they do not detectably, which is consistent with three explanations that cannot be separated: flood effects acting within one to four weeks are averaged away in monthly totals; a 2% hospital sample gives small, noisy counts; and the post-2010 drop dominates year-to-year variation. Weekly studies of Dhaka did find rainfall effects (Hashizume et al., 2008), so the null result is specific to pooled monthly data."),
  H2("Strength of the Evidence"),
  P("Every model was tested only on months after its training data, separated by a gap equal to the lead, and automated tests confirm that the original leakage bugs cannot return. All models were scored on identical folds, the lag analysis corrects for 28 tests, and every number in the dashboard, chatbot findings and this report is computed from saved result files."),
  H2("Limitations"),
  bullet("One pooled series, so H3 could not be tested; January 2011 and all of 2000 were reconstructed from table totals."),
  bullet("River discharge is a model reanalysis at two gauges, not measured flood extent, and NASA POWER is a reanalysis grid cell at Dhaka, not a rain gauge."),
  bullet("Prediction intervals were too narrow for every model, so stated uncertainty understates real uncertainty."),
  bullet("No human grading was done. The automatic grader is the same model that wrote the answers and agrees only moderately with the provisional grades on faithfulness (κ = 0.48). Three of the five chatbot sources are hand-written summaries."),
  bullet("Case data end in December 2021, so the live outlook is the usual seasonal pattern rather than a forecast of the current year."),

  H1("Recommendations and Future Work"),
  P("For anyone forecasting from similar data, three practices follow from this work. Start with a seasonal baseline: on a few hundred monthly points, SARIMA is hard to beat, and any machine-learning model should be reported against it and against seasonal naive. Audit for leakage before trusting results, using a gap equal to the forecast lead, past-only statistics and automated tests. Report null results with their resolution and sample limits."),
  numbered("**Per-site, weekly data:** a request to icddr,b for separate Dhaka and Matlab series has been drafted; it would test H3 and allow flood effects at the weekly scale."),
  numbered("**Recent case data:** monthly counts from 2022 onward would let the same SARIMA model forecast the current year instead of showing the seasonal pattern."),
  numbered("**Calibrated intervals:** widen or recalibrate prediction intervals so that 80% intervals contain about 80% of outcomes, and show the probability of an above-normal month on the dashboard."),
  numbered("**Human grading:** have two people grade a random sample of chatbot answers blind, to check the automatic grader where its agreement was weakest (faithfulness)."),
  numbered("**Primary sources:** replace the hand-written chatbot summaries with original documents such as the WHO cholera fact sheet."),

  H1("Conclusion"),
  P("CholeraWatch delivers a complete, tested system: a leak-free forecasting pipeline on real icddr,b data, an API and dashboard that serve its forecasts with their caveats, and a retrieval-augmented chatbot grounded in curated sources, the project's findings and its own forecast."),
  P("The empirical answer is clear. On 22 years of pooled monthly hospital counts, a seasonal SARIMA model forecasts cholera best among nine approaches, with 30% lower error than a seasonal-naive baseline at one month ahead and the best probabilistic scores. Machine-learning models, including an LSTM, and climate variables add no significant skill, and no climate anomaly is significantly associated with cholera once season and trend are accounted for. The most important next step is finer data: weekly series for urban and rural sites would let the project test the climate and site questions that pooled monthly data cannot answer."),
];

// ── APA 7th references (alphabetical, hanging indent) ────────
const refs = [
  "Benjamini, Y., & Hochberg, Y. (1995). Controlling the false discovery rate: A practical and powerful approach to multiple testing. *Journal of the Royal Statistical Society: Series B (Methodological), 57*(1), 289–300. https://doi.org/10.1111/j.2517-6161.1995.tb02031.x",
  "Box, G. E. P., Jenkins, G. M., Reinsel, G. C., & Ljung, G. M. (2015). *Time series analysis: Forecasting and control* (5th ed.). Wiley.",
  "Breiman, L. (2001). Random forests. *Machine Learning, 45*(1), 5–32. https://doi.org/10.1023/A:1010933404324",
  "Chen, T., & Guestrin, C. (2016). XGBoost: A scalable tree boosting system. In *Proceedings of the 22nd ACM SIGKDD International Conference on Knowledge Discovery and Data Mining* (pp. 785–794). ACM. https://doi.org/10.1145/2939672.2939785",
  "Cohen, J. (1968). Weighted kappa: Nominal scale agreement with provision for scaled disagreement or partial credit. *Psychological Bulletin, 70*(4), 213–220. https://doi.org/10.1037/h0026256",
  "Cormack, G. V., Clarke, C. L. A., & Buettcher, S. (2009). Reciprocal rank fusion outperforms Condorcet and individual rank learning methods. In *Proceedings of the 32nd International ACM SIGIR Conference on Research and Development in Information Retrieval* (pp. 758–759). ACM. https://doi.org/10.1145/1571941.1572114",
  "Das, R., Nasrin, S., Palit, P., Sobi, R. A., Sultana, A.-A., Khan, S. H., Haque, M. A., Nuzhat, S., Ahmed, T., Faruque, A. S. G., & Chisti, M. J. (2023). *Vibrio cholerae* in rural and urban Bangladesh, findings from hospital-based surveillance, 2000–2021. *Scientific Reports, 13*, Article 6411. https://doi.org/10.1038/s41598-023-33576-3",
  "Gneiting, T., & Raftery, A. E. (2007). Strictly proper scoring rules, prediction, and estimation. *Journal of the American Statistical Association, 102*(477), 359–378. https://doi.org/10.1198/016214506000001437",
  "Harrigan, S., Zsoter, E., Alfieri, L., Prudhomme, C., Salamon, P., Wetterhall, F., Barnard, C., Cloke, H., & Pappenberger, F. (2020). GloFAS-ERA5 operational global river discharge reanalysis 1979–present. *Earth System Science Data, 12*(3), 2043–2060. https://doi.org/10.5194/essd-12-2043-2020",
  "Hashizume, M., Armstrong, B., Hajat, S., Wagatsuma, Y., Faruque, A. S. G., Hayashi, T., & Sack, D. A. (2008). The effect of rainfall on the incidence of cholera in Bangladesh. *Epidemiology, 19*(1), 103–110. https://doi.org/10.1097/EDE.0b013e31815c09ea",
  "Hochreiter, S., & Schmidhuber, J. (1997). Long short-term memory. *Neural Computation, 9*(8), 1735–1780. https://doi.org/10.1162/neco.1997.9.8.1735",
  "Hyndman, R. J., & Athanasopoulos, G. (2021). *Forecasting: Principles and practice* (3rd ed.). OTexts. https://otexts.com/fpp3/",
  "Hyndman, R. J., Koehler, A. B., Ord, J. K., & Snyder, R. D. (2008). *Forecasting with exponential smoothing: The state space approach*. Springer. https://doi.org/10.1007/978-3-540-71918-2",
  "Kaufman, S., Rosset, S., Perlich, C., & Stitelman, O. (2012). Leakage in data mining: Formulation, detection, and avoidance. *ACM Transactions on Knowledge Discovery from Data, 6*(4), Article 15. https://doi.org/10.1145/2382577.2382579",
  "Koelle, K., Rodó, X., Pascual, M., Yunus, M., & Mostafa, G. (2005). Refractory periods and climate forcing in cholera dynamics. *Nature, 436*(7051), 696–700. https://doi.org/10.1038/nature03820",
  "Lewis, P., Perez, E., Piktus, A., Petroni, F., Karpukhin, V., Goyal, N., Küttler, H., Lewis, M., Yih, W., Rocktäschel, T., Riedel, S., & Kiela, D. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. *Advances in Neural Information Processing Systems, 33*, 9459–9474.",
  "NASA Langley Research Center. (n.d.). *POWER: Prediction of worldwide energy resources* [Data set]. Retrieved December 11, 2026, from https://power.larc.nasa.gov/",
  "Newey, W. K., & West, K. D. (1987). A simple, positive semi-definite, heteroskedasticity and autocorrelation consistent covariance matrix. *Econometrica, 55*(3), 703–708. https://doi.org/10.2307/1913610",
  "NOAA Physical Sciences Laboratory. (n.d.-a). *Niño 3.4 SST index from the HadISST1.1* [Data set]. Retrieved December 11, 2026, from https://psl.noaa.gov/data/timeseries/month/Nino34/",
  "NOAA Physical Sciences Laboratory. (n.d.-b). *Dipole mode index (DMI) monthly time-series* [Data set]. Retrieved December 11, 2026, from https://psl.noaa.gov/data/timeseries/month/DMI",
  "Nogueira, R., & Cho, K. (2019). *Passage re-ranking with BERT* (arXiv:1901.04085). arXiv. https://doi.org/10.48550/arXiv.1901.04085",
  "Pascual, M., Rodó, X., Ellner, S. P., Colwell, R., & Bouma, M. J. (2000). Cholera dynamics and El Niño–Southern Oscillation. *Science, 289*(5485), 1766–1769. https://doi.org/10.1126/science.289.5485.1766",
  "Qwen Team. (2024). *Qwen2.5 technical report* (arXiv:2412.15115). arXiv. https://doi.org/10.48550/arXiv.2412.15115",
  "Reimers, N., & Gurevych, I. (2019). Sentence-BERT: Sentence embeddings using Siamese BERT-networks. In *Proceedings of the 2019 Conference on Empirical Methods in Natural Language Processing* (pp. 3982–3992). Association for Computational Linguistics. https://doi.org/10.18653/v1/D19-1410",
  "Robertson, S., & Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and Trends in Information Retrieval, 3*(4), 333–389. https://doi.org/10.1561/1500000019",
  "Taylor, S. J., & Letham, B. (2018). Forecasting at scale. *The American Statistician, 72*(1), 37–45. https://doi.org/10.1080/00031305.2017.1380080",
  "Wilcoxon, F. (1945). Individual comparisons by ranking methods. *Biometrics Bulletin, 1*(6), 80–83. https://doi.org/10.2307/3001968",
  "World Health Organization. (n.d.). *Number of reported cases of cholera* [Data set]. Global Health Observatory. Retrieved December 11, 2026, from https://ghoapi.azureedge.net/api/CHOLERA_0000000001",
  "Zheng, L., Chiang, W.-L., Sheng, Y., Zhuang, S., Wu, Z., Zhuang, Y., Lin, Z., Li, Z., Li, D., Xing, E. P., Zhang, H., Gonzalez, J. E., & Stoica, I. (2023). Judging LLM-as-a-judge with MT-Bench and Chatbot Arena. *Advances in Neural Information Processing Systems, 36*, 46595–46623.",
];
const refParas = [H1plain("References"),
  ...refs.map((r) => new Paragraph({ alignment: AlignmentType.LEFT, spacing: { after: 60, line: 240 },
    indent: { left: 360, hanging: 360 }, children: runs(r, { size: 16 }) }))];

// ════════════════════════════════════════════════════════════
// APPENDICES (single column)
const W = TEXT_W;
const apx = [
  H1plain("Appendices"),
  H2plain("Appendix A. Tools and Libraries"),
  ...tableBlock("Tools and Libraries", ["Tool", "Purpose in this project"], [
    ["Python 3.13, pandas, NumPy", "Data loading, validation and feature engineering"],
    ["statsmodels", "SARIMA, SARIMAX, ETS and negative binomial regression"],
    ["XGBoost, scikit-learn", "Gradient-boosted trees and Random Forest"],
    ["Prophet, PyTorch", "Prophet forecasts and the LSTM network"],
    ["SciPy", "Paired Wilcoxon signed-rank tests"],
    ["pytest; GitHub Actions", "127 automated tests, including leakage guards, run on every push"],
    ["cdsapi", "GloFAS river discharge from the Copernicus Early Warning Data Store"],
    ["FastAPI; React + Vite", "Backend API and web dashboard"],
    ["Ollama + Qwen 2.5 (14B)", "Local large language model on a GPU server"],
    ["ChromaDB, all-MiniLM-L6-v2, BM25", "Vector store, embeddings and keyword search for retrieval"],
    ["matplotlib", "Report figures"],
  ], [3000, 6800], { label: "TABLE A1", alignLeftCols: [0, 1], size: 18 }),
  H2plain("Appendix B. Reproducing the Results"),
  P("All commands run from the project folder in PowerShell, inside the project's Python environment (`.\\.venv-local\\Scripts\\Activate.ps1`). The research pipeline runs on a laptop CPU; only the chatbot needs the GPU server, reached through an SSH tunnel (`scripts/ngw-tunnel.ps1`).", { noIndent: true, after: 60 }),
  ...tableBlock("Commands and Outputs", ["Step", "Command", "Output"], [
    ["Install and test", "`pip install -e \".[dev]\"`; `pytest -q`", "100 tests pass"],
    ["Forecast experiment", "`python scripts/run_two_site.py --cases data/raw/icddrb_monthly_cholera.csv --climate data/raw/climate_power_monthly.csv --indices data/raw/climate_indices_monthly.csv`", "`results/two_site_<time>/`"],
    ["Extended benchmark", "`python scripts/benchmark_extended.py`", "`results/benchmark_extended_<time>/`"],
    ["Train vs test accuracy", "`python scripts/train_test_metrics.py`", "`results/train_test_<time>/`"],
    ["Lag analysis", "`python scripts/analyze_lags.py` (same three arguments)", "`results/lag_analysis_<time>/`"],
    ["Figures", "`python scripts/make_figures.py`", "`paper/figures/`"],
    ["Chatbot sources and index", "`python scripts/build_findings_source.py`; `python chatbot.py --build-index`", "`chroma_db/`"],
    ["Deployment on the GPU server", "`.\\scripts\\deploy_ngw.ps1`; then `bash scripts/ngw_server.sh start` on the server", "API and dashboard on port 8000"],
    ["Chatbot evaluation", "`bash scripts/ngw_server.sh eval` on the server, or `python scripts/evaluate_rag.py run --questions data/eval/rag_eval_questions_v2.jsonl [--rerank]`", "`results/rag_eval_<time>/`"],
    ["Blind automatic grading", "`python scripts/grade_with_llm.py --dir results/rag_eval_<time>`; then `evaluate_rag.py score --sheet ...`", "`summary_llm_<model>.md`"],
    ["Web app", "`uvicorn app.api.main:app --port 8000`; `npm run dev` in `app/dashboard`", "http://localhost:5173"],
  ], [1900, 5900, 2000], { label: "TABLE A2", alignLeftCols: [0, 1, 2], size: 16 }),
  P("Source code: https://github.com/Krozlov/CholeraWatch (branch `real-data-and-leakage-fixes`).", { noIndent: true, after: 120 }),
  H2plain("Appendix C. Quality Assurance"),
  P("The test suite has 127 automated tests, all passing, including guards that fail if any leakage bug found in the original code returns. Forecasts from SARIMA, SARIMAX, ETS, the LSTM and the train/test script are unchanged when data after the forecast origin is overwritten with nonsense values.", { noIndent: true, after: 60 }),
  ...tableBlock("Leakage Bugs Found and Fixed", ["Issue", "Effect before the fix", "Fix", "Guarding test"], [
    ["Training labels overlapped the test window", "Inflated accuracy", "Gap equal to the forecast lead", "`test_training_labels_never_reach_test_window`"],
    ["Anomaly features used the full history", "Features \"knew\" future months", "Expanding past-only statistics", "`test_features_use_only_past_data`"],
    ["Outbreak threshold set from test data", "Metrics used unavailable information", "Threshold from training targets", "`test_outbreak_threshold_comes_from_training_data`"],
    ["Test windows one period too long", "Folds overlapped", "Exact window length", "`test_test_window_has_exact_length`"],
  ], [2300, 2200, 2100, 3200], { label: "TABLE A3", alignLeftCols: [0, 1, 2, 3], size: 16 }),
  H2plain("Appendix D. Data Access"),
  ...tableBlock("Where Each Dataset Comes From", ["Dataset", "Project file", "Link"], [
    ["Monthly confirmed *V. cholerae* cases (Das et al., 2023; CC BY 4.0)", "`data/raw/icddrb_monthly_cholera.csv`", "https://doi.org/10.1038/s41598-023-33576-3"],
    ["Rainfall, temperature, humidity (NASA POWER)", "`data/raw/climate_power_monthly.csv`", "https://power.larc.nasa.gov/"],
    ["Niño 3.4 anomaly (NOAA PSL)", "`data/raw/climate_indices_monthly.csv`", "https://psl.noaa.gov/data/timeseries/month/Nino34/"],
    ["Dipole Mode Index (NOAA PSL)", "`data/raw/climate_indices_monthly.csv`", "https://psl.noaa.gov/data/timeseries/month/DMI"],
  ], [3300, 3000, 3500], { label: "TABLE A4", alignLeftCols: [0, 1, 2], size: 16 }),
];

// ════════════════════════════════════════════════════════════
const page = (extra = {}) => ({ size: { width: PAGE_W, height: PAGE_H },
  margin: { top: M_TOP, bottom: M_BOT, left: M_LR, right: M_LR, footer: 560 }, ...extra });

function bodySections() {
  const two = (children) => ({ properties: { type: SectionType.CONTINUOUS, page: page(),
    column: { count: 2, space: COL_GAP, equalWidth: true } }, footers: { default: footer() }, children });
  const one = (children) => ({ properties: { type: SectionType.CONTINUOUS, page: page() },
    footers: { default: footer() }, children });
  const out = [];
  let cur = [];
  for (const item of [...body, ...refParas]) {
    if (item && item.SPLIT) { out.push(two(cur)); out.push(one(item.SPLIT)); cur = []; }
    else cur.push(item);
  }
  out.push(two(cur));
  return out;
}

const doc = new Document({
  creator: "Stefan Luciano Kencana; Lyonel Judson Saputra",
  title: "CholeraWatch: Forecasting Cholera Risk in Bangladesh",
  styles: {
    default: { document: { run: { font: FONT, size: 20 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 20, smallCaps: true, bold: false, color: "000000" },
        paragraph: { spacing: { before: 240, after: 120 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 20, italics: true, bold: false, color: "000000" },
        paragraph: { spacing: { before: 120, after: 60 }, keepNext: true, outlineLevel: 1 } },
    ],
  },
  numbering: { config: [
    { reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 288, hanging: 216 } } } }] },
    { reference: "numbers", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1)", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 360, hanging: 288 } } } }] },
  ] },
  sections: [
    { properties: { page: page() }, footers: { default: emptyFooter() }, children: cover },
    { properties: { type: SectionType.NEXT_PAGE, page: page({ pageNumbers: { start: 1, formatType: NumberFormat.DECIMAL } }) },
      footers: { default: footer() }, children: titleBlock },
    ...bodySections(),
    { properties: { type: SectionType.NEXT_PAGE, page: page() }, footers: { default: footer() }, children: apx },
  ],
});

Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync(path.join(__dirname, "CholeraWatch Final Report.docx"), buf);
  console.log("written", buf.length);
});
