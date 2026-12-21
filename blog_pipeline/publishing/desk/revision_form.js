{
  const catalog = __REVISIONS__;
  const field = id => document.getElementById(id);
  const picker = field("revisionPost");
  const input = field("revisionInput");
  const output = field("revisionOutput");
  const status = field("revisionStatus");
  const copy = field("revisionCopy");
  function updateRevision() {
    output.value = "";
    status.textContent = "";
    if (input.value.trim()) {
      try {
        const post = catalog[picker.selectedIndex];
        output.value = reviseArticle(input.value, post);
        status.textContent = output.value === input.value ? "이미 교정된 원문입니다." : "원문 대조 완료";
        if (post.slotMarkup && !input.value.includes('data-ad-vendor="adfit"')) {
          status.textContent = "원문 대조 완료 · 기존 빈 광고 자리에 AdFit 태그를 복원했습니다.";
        }
      } catch (error) {
        status.textContent = error.message;
      }
    }
    output.hidden = copy.disabled = !output.value;
  }
  function chooseRevision() {
    const post = catalog[picker.selectedIndex];
    field("liveArticle").href = "https://won0322.tistory.com/" + post.id;
    const art = field("revisionArt");
    art.hidden = !post.illustration;
    if (post.illustration) {
      const img = art.querySelector("img");
      img.alt = post.illustration.alt;
      img.src = field("revisionDownload").href = post.illustration.url;
      field("revisionDownload").download = "haru-" + post.id + ".webp";
    }
    field("revisionCount").textContent = "교정한 문단 " + post.changes.length + "개 읽기";
    field("revisionPreview").replaceChildren(...post.changes.map(([, text]) => {
      const item = document.createElement("li");
      item.textContent = text.replace(/<[^>]*>/g, "");
      return item;
    }));
    input.value = "";
    updateRevision();
  }
  picker.addEventListener("change", chooseRevision);
  input.addEventListener("input", updateRevision);
  copy.addEventListener("click", async () => {
    const value = output.value;
    if (!value) return;
    const ok = await copyText(value, "교정 HTML");
    if (output.value === value) status.textContent = ok ? "교정 HTML 복사 완료" : "아래 교정본을 직접 복사해 주세요.";
  });
  const requested = new URLSearchParams(location.search).get("revision");
  if (catalog.some(post => String(post.id) === requested)) {
    picker.value = requested;
    field("revisions").open = true;
  }
  chooseRevision();
  if (field("revisions").open) field("revisions").scrollIntoView();
}
