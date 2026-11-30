const reportTitles = { morning: "Утренний отчёт", evening: "Вечерний отчёт", closed: "Рынок закрыт" };
const number = new Intl.NumberFormat("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const signed = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2, signDisplay: "exceptZero" });
const day = new Intl.DateTimeFormat("ru-RU", { dateStyle: "long", timeZone: "UTC" });
const shortDay = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short", timeZone: "UTC" });
const updated = new Intl.DateTimeFormat("ru-RU", { dateStyle: "short", timeStyle: "short", timeZone: "Europe/Moscow" });

function element(tag, value, className) {
  const node = document.createElement(tag);
  if (value !== undefined) node.textContent = value;
  if (className) node.className = className;
  return node;
}

function sources(parent, links) {
  for (const link of links) {
    let url;
    try { url = new URL(link); } catch { continue; }
    if (url.protocol !== "https:" && url.protocol !== "http:") continue;
    const anchor = element("a", url.hostname.replace(/^www\./, ""), "source");
    anchor.href = url.href;
    anchor.target = "_blank";
    anchor.rel = "noopener noreferrer";
    parent.append(anchor);
  }
}

function sparkline(history, ticker) {
  if (!Array.isArray(history) || history.length < 2) return null;
  const figure = element("figure", undefined, "sparkline");
  const canvas = element("canvas");
  canvas.width = 640;
  canvas.height = 128;
  const values = history.map(point => point.close);
  const first = history[0], last = history.at(-1);
  const color = last.close < first.close ? "#ff799c" : "#55f4cf";
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", `${ticker}: ${history.map(point =>
    `${shortDay.format(new Date(point.date))}, ${number.format(point.close)} $`).join("; ")}`);
  const ctx = canvas.getContext("2d");
  const min = Math.min(...values), range = Math.max(...values) - min;
  const points = values.map((value, i) => [
    12 + i * 616 / (values.length - 1),
    range ? 104 - (value - min) / range * 86 : 64
  ]);
  const trace = () => {
    ctx.beginPath();
    for (const [x, y] of points) ctx.lineTo(x, y);
  };
  const fill = ctx.createLinearGradient(0, 0, 0, 128);
  fill.addColorStop(0, color + "35");
  fill.addColorStop(1, color + "00");
  trace();
  ctx.lineTo(points.at(-1)[0], 128);
  ctx.lineTo(points[0][0], 128);
  ctx.fillStyle = fill;
  ctx.fill();
  trace();
  ctx.strokeStyle = color;
  ctx.lineWidth = 4;
  ctx.lineJoin = "round";
  ctx.stroke();
  const [x, y] = points.at(-1);
  ctx.beginPath();
  ctx.arc(x, y, 5, 0, Math.PI * 2);
  ctx.fillStyle = color;
  ctx.fill();
  figure.append(canvas, element("figcaption", `Закрытие · ${shortDay.format(new Date(first.date))} – ${shortDay.format(new Date(last.date))}`));
  return figure;
}

function comparisonQuote(label, quote) {
  const block = element("div");
  block.append(element("p", label, "price-meta"));
  if (!quote) {
    block.append(element("p", "Цена недоступна", "price-meta"));
    return block;
  }
  block.append(element("p", `${number.format(quote.value)} $`, "value"));
  block.append(element("p", `${quote.label}${quote.date ? ` · ${shortDay.format(new Date(quote.date))}` : ""}`, "price-meta"));
  return block;
}

function stockCard(stock, showChart) {
  const card = element("details", undefined, "stock");
  const summary = element("summary", undefined, "stock-summary");
  const header = element("div", undefined, "stock-head");
  header.append(element("span", stock.ticker, "ticker"));
  if (stock.verdict) header.append(element("span", stock.verdict, stock.verdict === "пересмотреть" ? "verdict review" : "verdict"));
  summary.append(header);
  if (stock.comparison) {
    const { previous_price, change_pct } = stock.comparison;
    const prices = element("div", undefined, "price");
    prices.append(comparisonQuote("В утреннем отчёте", previous_price),
                  comparisonQuote("В вечернем отчёте", stock.price));
    if (Number.isFinite(change_pct)) {
      header.append(element("span", `${signed.format(change_pct)} %`, change_pct < 0 ? "change down" : "change"));
    }
    summary.append(prices);
  } else if (stock.price) {
    const price = element("div", undefined, "price");
    price.append(element("span", `${number.format(stock.price.value)} $`, "value"));
    if (typeof stock.price.change === "number") {
      price.append(element("span", `${signed.format(stock.price.change)} %`, stock.price.change < 0 ? "change down" : "change"));
    }
    summary.append(price, element("p", `${stock.price.label}${stock.price.date ? ` · ${shortDay.format(new Date(stock.price.date))}` : ""}`, "price-meta"));
    const chart = showChart && sparkline(stock.price.history, stock.ticker);
    if (chart) summary.append(chart);
  } else {
    summary.append(element("p", "Цена недоступна", "price-meta"));
  }
  summary.append(element("span", "Подробнее", "expand-label"));
  card.append(summary);
  const details = element("div", undefined, "stock-detail");
  if (stock.comparison) {
    const { previous_price, previous_verdict } = stock.comparison;
    if (previous_price?.link) {
      const previousSource = element("p", "Источник утренней цены", "price-meta");
      sources(previousSource, [previous_price.link]);
      details.append(previousSource);
    }
    if (previous_verdict) {
      details.append(element("p", `Утренний вывод — «${previous_verdict}».`));
    }
  }
  if (stock.price) {
    const priceSource = element("p", "Источник цены", "price-meta");
    sources(priceSource, [stock.price.link]);
    details.append(priceSource);
  }
  for (const news of stock.news) {
    const line = element("p", news.text, "news");
    sources(line, news.links);
    details.append(line);
  }
  for (const [key, label] of [
    ["bull", "Аргументы за"],
    ["bear", "Аргументы против"],
    ["rebuttals", "Ответы на аргументы за"]
  ]) {
    const points = stock.analysis?.[key];
    if (!points?.length) continue;
    const section = element("details", undefined, "analyst-view");
    section.append(element("summary", label));
    const list = element("ul");
    for (const point of points) {
      const row = element("li", point.text);
      sources(row, point.links);
      list.append(row);
    }
    section.append(list);
    details.append(section);
  }
  if (stock.financials.length) {
    details.append(element("h3", "Показатели"));
    const list = element("ul", undefined, "financials");
    for (const field of stock.financials) {
      const row = element("li", `${field.label} · ${number.format(field.value)} ${field.unit}`);
      if (field.period_end) row.append(element("span", ` · ${day.format(new Date(field.period_end))}`, "period"));
      sources(row, field.links);
      list.append(row);
    }
    details.append(list);
  }
  if (stock.gaps.length) {
    const gaps = element("ul", undefined, "gaps");
    for (const gap of stock.gaps) gaps.append(element("li", gap));
    details.append(gaps);
  }
  card.append(details);
  return card;
}

function alertGroups(items) {
  const groups = [];
  for (const item of items) {
    if (item.text.startsWith("Есть ещё срочное,")) continue;
    if (item.detail && groups.length) {
      groups.at(-1).details.push(item);
    } else {
      groups.push({ item, details: [] });
    }
  }
  const priority = ({ item }) => item.text.includes(", внимание:") ? 1 : 0;
  return groups.sort((a, b) => priority(a) - priority(b));
}

function alertCard({ item, details }) {
  const card = element("article", undefined, "alert-card");
  const [ticker, headline] = item.text.split(/:(.*)/s);
  if (headline && /^[A-Z][A-Z0-9.-]*$/.test(ticker)) {
    card.append(element("span", ticker, "alert-ticker"));
  }
  const title = element("p", headline && /^[A-Z][A-Z0-9.-]*$/.test(ticker) ? headline.trim() : item.text, "alert-headline");
  sources(title, item.links);
  card.append(title);
  for (const detail of details) {
    const [prefix, content] = detail.text.split(/:(.*)/s);
    if (prefix === "Риск" && content) {
      card.append(element("h3", "Почему это важно"), element("p", content.trim()));
    }
  }
  return card;
}

function summaryLines(report) {
  if (report.slot === "evening") {
    return report.summary.filter(line => line !== "Срочного нет.").map(line =>
      line === "Срочного нет, с утреннего отчета ничего нового." ? "С утра ничего существенного не изменилось." : line);
  }
  if (report.slot === "closed") return report.summary;
  const changes = report.stocks.map(stock => stock.price?.change).filter(Number.isFinite);
  const counts = [
    [changes.filter(change => change > 0).length, "рост"],
    [changes.filter(change => change < 0).length, "снижение"],
    [changes.filter(change => change === 0).length, "без движения"]
  ];
  const trend = counts.filter(([count]) => count).map(([count, label]) => `${label} · ${count}`).join(" / ");
  return trend ? [`Движение за сессию: ${trend}`, ...report.summary] : report.summary;
}

async function loadReport() {
  const find = (id) => document.getElementById(id);
  try {
    const eveningPage = new URLSearchParams(location.search).get("report") === "evening";
    const response = await fetch(eveningPage ? "evening.json" : "snapshot.json", { cache: "no-store" });
    if (!response.ok) throw new Error("snapshot unavailable");
    const report = await response.json();
    if (report.version !== 1 || !Object.hasOwn(reportTitles, report.slot)) throw new Error("unsupported snapshot");
    const morning = report.slot === "morning";
    const [first, ...rest] = alertGroups(report.urgent);
    const evening = report.slot === "evening";
    const displayedStocks = evening ? report.stocks.filter(stock => stock.comparison) : report.stocks;
    const stocks = displayedStocks.map(stock => stockCard(stock, morning));
    if (evening && stocks.length === 1) stocks[0].open = true;
    const lines = summaryLines(report);
    find("date").textContent = day.format(new Date(report.date));
    find("updated").textContent = report.archived
      ? "Архивный отчёт"
      : `Обновлено ${updated.format(new Date(report.updated_at))} МСК`;
    find("title").textContent = reportTitles[report.slot];
    find("status").textContent = "";
    if (eveningPage) {
      const morningLink = element("a", "Открыть утренний отчёт");
      morningLink.href = "./";
      find("status").append(morningLink);
    }
    if (first) {
      find("alerts-title").textContent = morning ? "Важная информация" : "Что изменилось с утра";
      find("alert-list").replaceChildren(alertCard(first));
      if (rest.length && morning) {
        const more = element("details", undefined, "more-alerts");
        more.append(element("summary", "Другие сигналы"), ...rest.map(alertCard));
        find("alert-list").append(more);
      } else {
        find("alert-list").append(...rest.map(alertCard));
      }
      find("alerts").hidden = false;
    }
    if (evening && stocks.length && !first) {
      find("stocks-title").textContent = "Что изменилось с утра";
    }
    find("stock-list").replaceChildren(...stocks);
    find("stocks").hidden = !stocks.length;
    find("overview-title").textContent = report.slot === "evening"
      ? (first ? "Итог проверки" : "Что изменилось с утра") : "Сводка";
    find("overview-list").replaceChildren(...lines.map(line => element("p", line)));
    find("overview").hidden = !lines.length;
    find("disclaimer").textContent = report.disclaimer;
  } catch {
    find("status").textContent = "Отчёт сейчас недоступен.";
  }
}

loadReport();
