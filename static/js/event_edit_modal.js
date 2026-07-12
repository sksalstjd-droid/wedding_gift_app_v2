(() => {
    const isDesktop = window.matchMedia(
        "(min-width: 1200px) and (hover: hover) and (pointer: fine)"
    ).matches;

    if (!isDesktop) return;

    const modal = document.getElementById("desktopEditModal");
    const form = document.getElementById("desktopEditForm");
    if (!modal || !form) return;

    const summarySide = document.getElementById("desktopEditModalSide");
    const summaryTarget = document.getElementById("desktopEditModalTarget");
    const returnUrlInput = document.getElementById("desktopEditReturnUrl");
    const envelopeInput = document.getElementById("desktopEditEnvelopeNo");
    const nameInput = document.getElementById("desktopEditName");
    const amountInput = document.getElementById("desktopEditAmount");
    const ticketInput = document.getElementById("desktopEditTicket");
    const memoInput = document.getElementById("desktopEditMemo");
    const createdBy = document.getElementById("desktopEditCreatedBy");
    const createdAt = document.getElementById("desktopEditCreatedAt");
    const updatedBy = document.getElementById("desktopEditUpdatedBy");
    const updatedAt = document.getElementById("desktopEditUpdatedAt");
    const errorBox = document.getElementById("desktopEditError");
    const saveButton = form.querySelector(".desktop-edit-save-button");
    const relationCustomInput = document.getElementById("desktopEditRelationCustom");
    const customRelationNote = document.getElementById("desktopEditCustomRelation");
    const relationClearButton = modal.querySelector("[data-edit-relation-clear]");
    const relationRadios = Array.from(modal.querySelectorAll(".desktop-edit-relation-radio"));
    const sideRadios = Array.from(modal.querySelectorAll("input[name='side']"));
    let previousFocus = null;

    function normalizePositiveInteger(value, fallback = "0") {
        const parsed = parseInt(String(value || "").replace(/[^\d]/g, ""), 10);
        return Number.isInteger(parsed) ? String(parsed) : fallback;
    }

    function clearError() {
        if (!errorBox) return;
        errorBox.hidden = true;
        errorBox.textContent = "";
    }

    function showError(message) {
        if (!errorBox) return;
        errorBox.textContent = message || "수정할 수 없습니다. 입력 내용을 확인해 주세요.";
        errorBox.hidden = false;
        errorBox.focus?.();
    }

    function setSaving(saving) {
        if (!saveButton) return;
        saveButton.disabled = saving;
        if (saving) {
            saveButton.dataset.originalHtml = saveButton.innerHTML;
            saveButton.textContent = "저장 중...";
        } else if (saveButton.dataset.originalHtml) {
            saveButton.innerHTML = saveButton.dataset.originalHtml;
            delete saveButton.dataset.originalHtml;
        }
    }

    function currentReturnUrl(giftId) {
        const base = `${window.location.pathname}${window.location.search}`;
        return giftId ? `${base}#gift-${giftId}` : base;
    }

    function editActionFromTrigger(trigger) {
        const rawUrl = trigger.dataset.baseEditUrl || trigger.getAttribute("href") || "";
        const url = new URL(rawUrl, window.location.origin);
        return url.pathname;
    }

    function clearRelations() {
        relationRadios.forEach((radio) => { radio.checked = false; });
        if (relationCustomInput) relationCustomInput.value = "";
        if (customRelationNote) {
            customRelationNote.hidden = true;
            customRelationNote.textContent = "";
        }
        relationClearButton?.classList.add("active");
    }

    function selectRelation(relationName) {
        const normalized = (relationName || "").trim();
        relationRadios.forEach((radio) => { radio.checked = false; });
        relationClearButton?.classList.remove("active");
        if (relationCustomInput) relationCustomInput.value = "";
        if (customRelationNote) {
            customRelationNote.hidden = true;
            customRelationNote.textContent = "";
        }

        if (!normalized) {
            clearRelations();
            return;
        }

        const matched = relationRadios.find((radio) => radio.value === normalized);
        if (matched) {
            matched.checked = true;
            return;
        }

        if (relationCustomInput) relationCustomInput.value = normalized;
        if (customRelationNote) {
            customRelationNote.hidden = false;
            customRelationNote.textContent = `현재 관계: ${normalized}`;
        }
    }

    function sideLabel(side) {
        const sideRadio = sideRadios.find((radio) => radio.value === side);
        const label = sideRadio ? modal.querySelector(`label[for="${sideRadio.id}"]`) : null;
        return label ? label.textContent.trim().replace(/[♥♡]\s*/, "") : "";
    }

    function populateForm(trigger) {
        const card = trigger.closest(".record-card");
        if (!card) return false;

        const giftId = card.dataset.giftId || "";
        const side = card.dataset.side || "a";
        const amountManwon = Math.max(1, Math.floor(Number(card.dataset.amount || "0") / 10000));

        form.action = editActionFromTrigger(trigger);
        if (returnUrlInput) returnUrlInput.value = currentReturnUrl(giftId);
        if (envelopeInput) envelopeInput.value = card.dataset.envelope || "";
        if (nameInput) nameInput.value = card.dataset.name || "";
        if (amountInput) amountInput.value = String(amountManwon || "");
        if (ticketInput) ticketInput.value = normalizePositiveInteger(card.dataset.ticket, "0");
        if (memoInput) memoInput.value = card.dataset.memo || "";
        if (createdBy) createdBy.textContent = card.dataset.createdBy || "-";
        if (createdAt) createdAt.textContent = card.dataset.createdAt || "-";
        if (updatedBy) updatedBy.textContent = card.dataset.updatedBy || "-";
        if (updatedAt) updatedAt.textContent = card.dataset.updatedAt || "-";

        sideRadios.forEach((radio) => {
            radio.checked = radio.value === side;
        });
        selectRelation(card.dataset.relation || "");

        if (summaryTarget) {
            const sideText = sideLabel(side);
            const envelopeNo = card.dataset.envelope || "";
            const name = card.dataset.name || "";
            if (summarySide) {
                summarySide.textContent = sideText;
                summarySide.classList.toggle("bride-text", side === "a");
                summarySide.classList.toggle("groom-text", side === "b");
            }
            const separator = sideText ? " · " : "";
            summaryTarget.textContent = `${separator}${envelopeNo ? `#${envelopeNo} · ` : ""}${name || "선택한 내역"}님의 입력 정보를 수정합니다.`;
        }

        return true;
    }

    function openModal(trigger) {
        previousFocus = trigger;
        if (!populateForm(trigger)) return;
        clearError();
        setSaving(false);
        modal.hidden = false;
        document.body.classList.add("desktop-edit-modal-open");
        window.setTimeout(() => nameInput?.focus(), 0);
    }

    function closeModal() {
        modal.hidden = true;
        document.body.classList.remove("desktop-edit-modal-open");
        previousFocus?.focus?.();
        previousFocus = null;
    }

    document.querySelectorAll("[data-edit-modal-trigger]").forEach((trigger) => {
        trigger.addEventListener("click", (event) => {
            event.preventDefault();
            openModal(trigger);
        });
    });

    modal.querySelectorAll("[data-edit-modal-close]").forEach((button) => {
        button.addEventListener("click", closeModal);
    });

    modal.addEventListener("click", (event) => {
        if (event.target === modal) closeModal();
    });

    document.addEventListener("keydown", (event) => {
        if (modal.hidden || event.key !== "Escape") return;
        event.preventDefault();
        closeModal();
    });

    relationClearButton?.addEventListener("click", clearRelations);
    relationRadios.forEach((radio) => {
        radio.addEventListener("change", () => {
            if (!radio.checked) return;
            relationClearButton?.classList.remove("active");
            if (relationCustomInput) relationCustomInput.value = "";
            if (customRelationNote) {
                customRelationNote.hidden = true;
                customRelationNote.textContent = "";
            }
        });
    });

    modal.querySelectorAll("[data-edit-ticket-delta]").forEach((button) => {
        button.addEventListener("click", () => {
            if (!ticketInput) return;
            const current = parseInt(ticketInput.value || "0", 10);
            const delta = parseInt(button.dataset.editTicketDelta || "0", 10);
            ticketInput.value = String(Math.max(0, (Number.isInteger(current) ? current : 0) + delta));
        });
    });

    [envelopeInput, amountInput, ticketInput].forEach((input) => {
        input?.addEventListener("input", () => {
            input.value = input.value.replace(/[^\d]/g, "");
        });
    });

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        clearError();

        setSaving(true);
        try {
            const response = await fetch(form.action, {
                method: "POST",
                body: new FormData(form),
                headers: {
                    "X-Requested-With": "XMLHttpRequest",
                    "Accept": "application/json"
                }
            });
            const contentType = response.headers.get("content-type") || "";
            if (!contentType.includes("application/json")) {
                showError("수정 결과를 확인할 수 없습니다. 새로고침 후 다시 시도해 주세요.");
                setSaving(false);
                return;
            }
            const payload = await response.json();
            if (!response.ok || !payload.ok) {
                showError(payload.message || "수정할 수 없습니다. 입력 내용을 확인해 주세요.");
                setSaving(false);
                return;
            }
            const targetUrl = new URL(
                payload.redirect_url || returnUrlInput?.value || window.location.href,
                window.location.origin
            );
            const isSameDocument =
                targetUrl.origin === window.location.origin &&
                targetUrl.pathname === window.location.pathname &&
                targetUrl.search === window.location.search;

            window.location.href = targetUrl.href;
            if (isSameDocument) {
                window.location.reload();
            }
        } catch (error) {
            showError("저장 중 문제가 발생했습니다. 다시 시도해 주세요.");
            setSaving(false);
        }
    });
})();
