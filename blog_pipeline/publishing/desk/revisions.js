// Keep the original source, including Tistory image tokens and formatting, byte for byte
// outside matched paragraphs, selected illustrations and verified empty AdFit slots.
function reviseArticle(source, post) {
  const count = pattern => (source.match(pattern) || []).length;
  const blank = '<div class="ad-slot">&nbsp;</div>';
  if (post.slotMarkup && source.includes(blank)) {
    if (count(/<div class="ad-slot">/g) !== 1 || /data-ad-vendor|data-ke-type="revenue"|kakao_ad_area/.test(source) ||
        source.indexOf(blank) < source.indexOf("<article ") || source.indexOf(blank) > source.indexOf("</article>")) {
      throw new Error("광고가 중복되거나 위치가 다릅니다. 원문을 확인하세요.");
    }
    source = source.replace(blank, '<div class="ad-slot">' + post.slotMarkup + '</div>');
  }
  // Older posts can contain the embedded widget itself, without an editor marker.
  const widgets = count(/<ins\b[^>]*class="kakao_ad_area"[^>]*data-ad-unit="[^"]+"/gi);
  const markers = count(/data-ad-vendor="adfit"/g);
  const art = post.illustration;
  const hasArt = art && [...source.matchAll(/<img\b[^>]*?\ssrc=(["'])(.*?)\1[^>]*>/gi)]
    .some(match => match[2] === art.url);
  if (!source.includes('<article class="' + post.article + '"') ||
      count(/<article\b/gi) !== 1 || count(/<\/article>/gi) !== 1 ||
      count(/\[##_Image\|[\s\S]*?_##\]/g) !== post.images ||
      count(/<img\b/gi) !== (post.externalImages ?? 0) + (hasArt ? 1 : 0) ||
      markers + widgets !== (post.ads ?? 1) ||
      widgets !== count(/<ins\b[^>]*class="kakao_ad_area"/gi) ||
      count(/<pre\b/gi) !== post.code || count(/<table\b/gi) !== post.tables) {
    throw new Error("선택한 글의 HTML 전체를 확인하세요. 이미지, 광고, 표, 코드가 모두 필요합니다.");
  }

  const entities = {lsquo:"‘", rsquo:"’", ldquo:"“", rdquo:"”", middot:"·",
    ndash:"–", mdash:"—", hellip:"…", times:"×", plusmn:"±", minus:"−", divide:"÷", le:"≤", ge:"≥", rarr:"→", nbsp:" ", asymp:"≈", lt:"<", gt:">", quot:'"', amp:"&"};
  function normalize(text) {
    // Tistory serializes strong/em as b/i when reopening an article.
    return text.replace(/<(\/?)b>/g, "<$1strong>").replace(/<(\/?)i>/g, "<$1em>")
      .replace(/&([a-z]+);/g, (entity, name) => entities[name] ?? entity)
      .replace(/&#(\d+);/g, (_, n) => String.fromCodePoint(Number(n)))
      .replace(/\s+/g, " ").trim();
  }
  const revisions = new Map();
  for (const [original, edited] of post.changes) {
    revisions.set(normalize(original), edited);
    revisions.set(normalize(edited), edited);
  }
  const seen = new Set();
  const output = source.replace(/(<p\b[^>]*>)([\s\S]*?)(<\/p>)/gi, (paragraph, open, text, close) => {
    const edited = revisions.get(normalize(text));
    if (!edited) return paragraph;
    if (seen.has(edited)) throw new Error("교정 대상 문단이 중복됩니다. 원문을 확인하세요.");
    seen.add(edited);
    const result = open + edited + close;
    if (!art || hasArt || edited !== post.changes[0][1]) return result;
    const alt = art.alt.replaceAll("&", "&amp;").replaceAll('"', "&quot;").replaceAll("<", "&lt;");
    return result + '\n<figure style="margin:24px 0"><img src="' + art.url + '" alt="' + alt +
      '" width="1200" height="630" style="display:block;width:100%;height:auto" /></figure>';
  });
  if (seen.size !== post.changes.length) {
    throw new Error("원문과 다른 문단이 있습니다. 최근 수정 내용을 보호하기 위해 복사를 멈췄습니다.");
  }
  return output;
}
