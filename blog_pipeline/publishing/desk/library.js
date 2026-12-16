    const get = id => document.getElementById(id);
    const search = get("search");
    const categoryFilter = get("categoryFilter");
    const activeCategories = new Set(Array.from(categoryFilter.querySelectorAll("optgroup option"), o => o.value));
    const compact = value => value.normalize("NFC").toLowerCase().replace(/[\s./-]/g, "");
    const groups = Array.from(document.querySelectorAll(".draft-group"));
    const today = new Intl.DateTimeFormat("sv-SE", {timeZone:"Asia/Seoul"}).format(new Date());

    function filterLibrary() {
      const term = compact(search.value);
      const category = categoryFilter.value;
      let count = 0;
      for (const group of groups) {
        let matches = 0;
        for (const button of group.querySelectorAll(".draft-btn")) {
          const draft = byId.get(button.dataset.draftId);
          const text = [draft.title, draft.category, draft.tags, draft.publish_date, draft.refreshed_on].join(" ");
          const inGroup = category === "archive" ? !activeCategories.has(draft.category)
            : !category || draft.category === category;
          button.hidden = !inGroup || !compact(text).includes(term);
          if (!button.hidden) matches++;
        }
        group.hidden = matches === 0;
        count += matches;
      }
      get("count").textContent = count;
      get("noMatch").hidden = count > 0 || !drafts.length;
      get("drafts").scrollTop = 0;
    }

    function expandLibrary(open) {
      document.querySelector(".library").classList.toggle("expanded", open);
      get("toggleLibrary").setAttribute("aria-expanded", String(open));
      get("toggleLibrary").textContent = open ? "목록 닫기" : "목록 열기";
    }

    function resetLibrary() {
      search.value = "";
      categoryFilter.value = "";
      filterLibrary();
    }
    search.addEventListener("input", filterLibrary);
    categoryFilter.addEventListener("change", filterLibrary);
    get("resetSearch").addEventListener("click", resetLibrary);
    get("toggleLibrary").addEventListener("click", () => expandLibrary(!document.querySelector(".library").classList.contains("expanded")));
    get("latestButton").disabled = !latest;
    get("latestButton").addEventListener("click", () => { resetLibrary(); selectDraft(latest); });
    get("retry").addEventListener("click", () => selectDraft(current.draft_id, true));
    get("toggleLibrary").closest("aside").addEventListener("keydown", event => {
      if (event.key === "Escape" && get("toggleLibrary").offsetWidth) {
        expandLibrary(false);
        get("toggleLibrary").focus();
      }
    });

    let imagesReady = false;
    let loadFailed = false;
    function renderCover(assets, revision, retry) {
      const strip = get("strip");
      const state = get("imageState");
      strip.replaceChildren();
      state.className = "";
      imagesReady = false;
      const cover = selectCoverAsset(assets);
      els.imageCard.hidden = !cover;
      if (!cover) {
        state.textContent = "이미지 정보 없음";
        return;
      }
      const ordered = [cover, ...assets.filter(a => a !== cover)];
      let active = 0;
      const photos = [];
      function show(index) {
        active = index;
        const asset = ordered[index];
        const photo = photos[index];
        const label = asset.kind === "cover" ? "대표 이미지" : "본문 " + (index + (cover.kind === "cover" ? 0 : 1));
        els.coverPreview.alt = asset.alt || asset.title || label;
        els.coverPreview.hidden = photo.failed;
        if (!photo.failed) els.coverPreview.src = photo.src;
        get("imageLabel").textContent = label;
        els.coverTitle.textContent = photo.failed ? "이미지를 불러오지 못했습니다." :
          photo.loaded ? photo.naturalWidth + " × " + photo.naturalHeight + " · " + filenameFromUrl(photo.src).split(".").pop().toUpperCase() : "불러오는 중…";
        els.coverDownload.removeAttribute("href");
        if (photo.loaded) {
          els.coverDownload.href = photo.src;
          els.coverDownload.download = current.draft_id + "-" + filenameFromUrl(photo.src);
          els.coverDownload.setAttribute("aria-label", label + " 다운로드");
        }
        Array.from(strip.children).forEach((b,i) => b.setAttribute("aria-pressed", String(i === index)));
      }
      function update() {
        const loaded = photos.filter(photo => photo.loaded).length;
        const failed = photos.filter(photo => photo.failed).length;
        imagesReady = loaded === ordered.length;
        state.classList.toggle("failed", failed > 0);
        state.textContent = failed ? "이미지 " + failed + "장 연결 실패" :
          imagesReady ? "이미지 " + loaded + "장 확인" : "이미지 확인 중 " + loaded + "/" + ordered.length;
        if (failed) get("retry").hidden = false;
        updateCopyState();
      }
      ordered.forEach((asset, index) => {
        const button = document.createElement("button");
        button.type = "button";
        button.setAttribute("aria-label", asset.title || "이미지 " + (index + 1));
        const photo = new Image();
        photos.push(photo);
        photo.alt = "";
        const timer = setTimeout(() => finish(false), 15000);
        function finish(ok) {
          clearTimeout(timer);
          if (revision !== selectionRevision || photo.loaded || photo.failed) return;
          photo.loaded = ok;
          photo.failed = !ok;
          if (!ok) button.textContent = "실패";
          if (index === active) show(index);
          update();
        }
        photo.onload = () => finish(photo.naturalWidth > 0);
        photo.onerror = () => finish(false);
        const url = new URL(asset.preview_src || asset.url, location.href);
        if (retry) url.searchParams.set("retry", Date.now());
        photo.src = url.href;
        button.append(photo);
        button.addEventListener("click", () => show(index));
        strip.append(button);
      });
      show(0);
      update();
    }
