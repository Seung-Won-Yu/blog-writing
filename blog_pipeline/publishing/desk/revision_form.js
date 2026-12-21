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
        output.value = reviseArticle(input.value, catalog[picker.selectedIndex]);
        status.textContent = output.value === input.value ? "이미 교정된 원문입니다." : "원문 대조 완료";
      } catch (error) {
        status.textContent = error.message;
      }
    }
    output.hidden = copy.disabled = !output.value;
  }
  function chooseRevision() {
    const post = catalog[picker.selectedIndex];
    field("liveArticle").href = "https://won0322.tistory.com/" + post.id;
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
}
