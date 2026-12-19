"use strict";
(async () => {
  const container = document.getElementById("stories");
  const status = document.getElementById("status");
  const sameSite = (value, prefix) => {
    try {
      const url = new URL(value, location.origin);
      return url.origin === location.origin && url.pathname.startsWith(prefix) && !url.search && !url.hash ? url.href : null;
    } catch { return null; }
  };
  const text = (item, name) => item.querySelector(name)?.textContent || "";
  const make = (tag, cls, value) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (value) e.textContent = value;
    return e;
  };
  try {
    const response = await fetch("/rss.xml", {cache: "no-store"});
    if (!response.ok) throw Error("RSS unavailable");
    const xml = new DOMParser().parseFromString(await response.text(), "application/xml");
    if (xml.querySelector("parsererror")) throw Error("Invalid RSS");
    const fragment = document.createDocumentFragment();
    const seen = new Set();
    for (const item of xml.querySelectorAll("channel > item")) {
      const link = sameSite(text(item, "link"), "/articles/");
      const coverValue = item.querySelector("enclosure")?.getAttribute("url");
      const legacyCover = sameSite(coverValue, "/assets/cover.jpg");
      const cover = sameSite(coverValue, "/assets/articles/") ||
        (legacyCover === new URL("/assets/cover.jpg", location.origin).href ? legacyCover : null);
      const title = text(item, "title");
      if (!link || !cover || !title || seen.has(link)) throw Error("Invalid catalog item");
      seen.add(link);
      const a = make("a", "story"); a.href = link;
      const imageWrap = make("div", "story-image");
      const img = make("img"); img.src = cover; img.alt = title; img.loading = "lazy"; imageWrap.append(img);
      const info = make("div", "story-text");
      info.append(make("h3", "", title), make("p", "", text(item, "description")));
      const bottom = make("div", "story-bottom");
      const date = new Date(text(item, "pubDate"));
      const time = make("time", "", Number.isNaN(date.valueOf()) ? "" : new Intl.DateTimeFormat("ru-RU", {dateStyle:"medium", timeZone:"America/Sao_Paulo"}).format(date));
      if (!Number.isNaN(date.valueOf())) time.dateTime = date.toISOString();
      bottom.append(time, make("span", "", "Читать статью ↗")); info.append(bottom);
      a.append(imageWrap, info); fragment.append(a);
    }
    if (!seen.size) throw Error("Empty RSS");
    container.replaceChildren(fragment);
    status.textContent = "Материалов: " + seen.size;
  } catch {
    status.replaceChildren(document.createTextNode("Каталог временно недоступен. Все статьи есть в "), Object.assign(make("a", "", "RSS"), {href:"/rss.xml"}), document.createTextNode("."));
  }
})();
