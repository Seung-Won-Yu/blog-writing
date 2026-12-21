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
        const date = group.querySelector("time");
        date.textContent = date.dateTime + " · " + matches + "건";
        count += matches;
      }
      get("count").textContent = count;
      get("noMatch").hidden = count > 0 || !drafts.length;
      get("drafts").scrollTop = 0;
    }

    function scrollToSelection(active) {
      const group = active.closest(".draft-group");
      const list = get("drafts");
      list.scrollTop = group.offsetTop;
      if (active.offsetTop + active.offsetHeight > list.scrollTop + list.clientHeight) {
        list.scrollTop = active.offsetTop;
      }
    }

    function expandLibrary(open) {
      document.querySelector(".library").classList.toggle("expanded", open);
      get("toggleLibrary").setAttribute("aria-expanded", String(open));
      get("toggleLibrary").textContent = open ? "목록 닫기" : "목록 열기";
      const active = document.querySelector(".draft-btn.is-active");
      if (open && active?.offsetHeight) scrollToSelection(active);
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

    const viewer = get("imageViewer");
    viewer.addEventListener("click", event => {
      if (event.target !== viewer) return;
      const box = viewer.getBoundingClientRect();
      if (event.clientX < box.left || event.clientX > box.right ||
          event.clientY < box.top || event.clientY > box.bottom) viewer.close();
    });
    viewer.addEventListener("keydown", event => {
      if (event.key === "ArrowRight") get("nextImage").click();
      if (event.key === "ArrowLeft") get("previousImage").click();
    });
    let imagesReady = false;
    let loadFailed = false;
    function renderCover(assets, revision, retry) {
      const strip = get("strip");
      const state = get("imageState");
      viewer.close();
      strip.replaceChildren();
      strip.scrollLeft = 0;
      const quick = get("quickDownload");
      quick.removeAttribute("href");
      state.className = "";
      imagesReady = false;
      const cover = current.thumbnail || selectCoverAsset(assets);
      els.imageCard.hidden = !cover;
      if (!cover) {
        state.textContent = "이미지 정보 없음";
        return;
      }
      // The original lead can still occur in the article, even when marked as a cover.
      const ordered = current.thumbnail
        ? [cover, ...assets.map(asset => ({...asset, kind: "body"}))]
        : [cover, ...assets.filter(a => a !== cover)];
      let active = -1;
      get("previousImage").disabled = get("nextImage").disabled = ordered.length < 2;
      get("previousImage").onclick = () => show((active + ordered.length - 1) % ordered.length);
      get("nextImage").onclick = () => show((active + 1) % ordered.length);
      const imageLabel = index => ordered[index].kind === "cover" ? "대표" :
        "본문 " + (index + (cover.kind === "cover" ? 0 : 1));
      const photos = [];
      function show(index) {
        active = index;
        const asset = ordered[index];
        const photo = photos[index];
        const label = imageLabel(index) + " 이미지";
        get("position").textContent = (index + 1) + " / " + ordered.length;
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
        if (!viewer.open) viewer.showModal();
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
        button.setAttribute("aria-label", imageLabel(index) + " 이미지 확대");
        button.setAttribute("aria-haspopup", "dialog");
        button.title = asset.alt || asset.title || imageLabel(index);
        const photo = new Image();
        photos.push(photo);
        photo.alt = "";
        const timer = setTimeout(() => finish(false), 15000);
        function finish(ok) {
          clearTimeout(timer);
          if (revision !== selectionRevision || photo.loaded || photo.failed) return;
          photo.loaded = ok;
          photo.failed = !ok;
          if (!ok) {
            button.textContent = imageLabel(index) + " 실패";
            button.disabled = true;
          } else if (index === 0) {
            quick.href = photo.src;
            quick.download = current.draft_id + "-" + filenameFromUrl(photo.src);
            quick.lastChild.textContent = asset.kind === "cover" ? "대표 저장" : "사진 저장";
          }
          if (viewer.open && index === active) show(index);
          update();
        }
        photo.onload = () => finish(photo.naturalWidth > 0);
        photo.onerror = () => finish(false);
        const url = new URL(asset.preview_src || asset.url, location.href);
        if (retry) url.searchParams.set("retry", Date.now());
        photo.src = url.href;
        button.append(photo, imageLabel(index));
        button.addEventListener("click", () => show(index));
        strip.append(button);
      });
      update();
    }
