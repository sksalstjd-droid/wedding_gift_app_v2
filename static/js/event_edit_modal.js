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
    const relationBlock = modal.querySelector(".desktop-edit-relation-block");
    const relationGrid = document.getElementById("desktopEditRelationGrid");
    const relationTools = modal.querySelector("[data-edit-relation-tools]");
    const relationAddInput = modal.querySelector(".desktop-edit-relation-add-input");
    const relationAddButton = modal.querySelector("[data-edit-relation-add]");
    const relationManageButton = modal.querySelector("[data-edit-relation-manage]");
    const relationNotice = document.getElementById("desktopEditRelationNotice");
    const sideRadios = Array.from(modal.querySelectorAll("input[name='side']"));
    let previousFocus = null;
    let isRelationManaging = false;
    let relationNoticeTimer = null;
    let errorTimer = null;

    function normalizePositiveInteger(value, fallback = "0") {
        const parsed = parseInt(String(value || "").replace(/[^\d]/g, ""), 10);
        return Number.isInteger(parsed) ? String(parsed) : fallback;
    }

    function clearError() {
        if (errorTimer) {
            window.clearTimeout(errorTimer);
            errorTimer = null;
        }
        if (!errorBox) return;
        errorBox.hidden = true;
        errorBox.textContent = "";
    }

    function relationCompareKey(value) {
        return String(value || "").replace(/\s+/g, "").trim();
    }

    function relationRadios() {
        return Array.from(modal.querySelectorAll(".desktop-edit-relation-radio"));
    }

    function clearRelationNotice() {
        if (relationNoticeTimer) {
            window.clearTimeout(relationNoticeTimer);
            relationNoticeTimer = null;
        }
        if (!relationNotice) return;
        relationNotice.hidden = true;
        relationNotice.textContent = "";
        delete relationNotice.dataset.state;
    }

    function showRelationNotice(message, state = "info") {
        if (!relationNotice) return;
        if (relationNoticeTimer) window.clearTimeout(relationNoticeTimer);
        relationNotice.textContent = message || "관계 정보를 확인해 주세요.";
        relationNotice.dataset.state = state;
        relationNotice.hidden = false;
        relationNoticeTimer = window.setTimeout(() => {
            clearRelationNotice();
        }, 1700);
    }

    function setRelationManageMode(enabled) {
        isRelationManaging = Boolean(enabled);
        relationBlock?.classList.toggle("is-managing", isRelationManaging);
        if (relationManageButton) {
            relationManageButton.textContent = isRelationManaging ? "완료" : "관리";
            relationManageButton.setAttribute("aria-pressed", isRelationManaging ? "true" : "false");
        }
    }

    function showError(message) {
        if (!errorBox) return;
        if (errorTimer) window.clearTimeout(errorTimer);
        errorBox.textContent = message || "수정할 수 없습니다. 입력 내용을 확인해 주세요.";
        errorBox.hidden = false;
        errorBox.focus?.();
        errorTimer = window.setTimeout(() => {
            clearError();
        }, 1700);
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
        relationRadios().forEach((radio) => { radio.checked = false; });
        if (relationCustomInput) relationCustomInput.value = "";
        if (customRelationNote) {
            customRelationNote.hidden = true;
            customRelationNote.textContent = "";
        }
    }

    function selectRelation(relationName) {
        const normalized = (relationName || "").trim();
        const radios = relationRadios();
        radios.forEach((radio) => { radio.checked = false; });
        if (relationCustomInput) relationCustomInput.value = "";
        if (customRelationNote) {
            customRelationNote.hidden = true;
            customRelationNote.textContent = "";
        }

        if (!normalized) {
            clearRelations();
            return;
        }

        const matched = radios.find((radio) => relationCompareKey(radio.value) === relationCompareKey(normalized));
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

    function findModalRelationOption(relationName) {
        const compareKey = relationCompareKey(relationName);
        return Array.from(modal.querySelectorAll("[data-edit-relation-option]")).find(
            (option) => relationCompareKey(option.dataset.relationName) === compareKey
        );
    }

    function createModalRelationOption(category) {
        if (!relationGrid) return null;
        const existing = findModalRelationOption(category.name);
        if (existing) return existing;

        const option = document.createElement("div");
        option.className = "desktop-edit-relation-option";
        option.dataset.editRelationOption = "";
        option.dataset.categoryId = String(category.id);
        option.dataset.relationName = category.name;
        option.dataset.checkUrl = category.check_url || "";
        option.dataset.deleteUrl = category.delete_url || "";

        const radio = document.createElement("input");
        radio.type = "radio";
        radio.id = `desktop_edit_relation_${category.id}`;
        radio.name = "relation";
        radio.className = "desktop-edit-relation-radio";
        radio.value = category.name;

        const label = document.createElement("label");
        label.htmlFor = radio.id;
        label.textContent = category.name;

        const deleteButton = document.createElement("button");
        deleteButton.type = "button";
        deleteButton.className = "desktop-edit-relation-delete";
        deleteButton.dataset.editRelationDelete = "";
        deleteButton.title = `${category.name} 삭제`;
        deleteButton.setAttribute("aria-label", `${category.name} 삭제`);
        deleteButton.tabIndex = -1;
        deleteButton.textContent = "×";

        option.append(radio, label, deleteButton);
        relationGrid.appendChild(option);
        return option;
    }

    function syncInputRelationAdded(category) {
        const inputGrid = document.querySelector(".compact-relation-buttons");
        if (!inputGrid) return;
        const existingRadio = Array.from(inputGrid.querySelectorAll("input[name='relation_preset']")).find(
            (radio) => relationCompareKey(radio.value) === relationCompareKey(category.name)
        );
        if (existingRadio) return;

        const radio = document.createElement("input");
        radio.type = "radio";
        radio.id = `relation_${category.id}`;
        radio.name = "relation_preset";
        radio.value = category.name;

        const label = document.createElement("label");
        label.htmlFor = radio.id;
        label.className = "relation-button";
        label.dataset.relationDelete = "1";
        label.dataset.relationName = category.name;
        label.dataset.checkUrl = category.check_url || "";
        label.dataset.deleteUrl = category.delete_url || "";
        label.textContent = category.name;

        inputGrid.append(radio, label);
    }

    function syncDeletedRelation(relationName) {
        const compareKey = relationCompareKey(relationName);
        document.querySelectorAll(".record-card[data-relation]").forEach((card) => {
            if (relationCompareKey(card.dataset.relation) !== compareKey) return;
            card.dataset.relation = "";
            card.querySelectorAll(".record-relation-value").forEach((label) => {
                label.textContent = "미분류";
            });
        });

        const inputGrid = document.querySelector(".compact-relation-buttons");
        if (!inputGrid) return;
        const radio = Array.from(inputGrid.querySelectorAll("input[name='relation_preset']")).find(
            (item) => relationCompareKey(item.value) === compareKey
        );
        if (!radio) return;
        const label = inputGrid.querySelector(`label[for="${radio.id}"]`);
        radio.remove();
        label?.remove();
    }

    async function addRelationFromModal() {
        if (!relationAddInput || !relationAddButton) return;
        const relationName = relationCompareKey(relationAddInput.value);
        if (!relationName) {
            showRelationNotice("관계명을 입력해 주세요.", "error");
            relationAddInput.focus();
            return;
        }

        const addUrl = relationTools?.dataset.addUrl || "";
        if (!addUrl) {
            showRelationNotice("관계를 추가할 수 없습니다. 다시 확인해 주세요.", "error");
            return;
        }

        relationAddButton.disabled = true;
        clearRelationNotice();
        try {
            const response = await fetch(addUrl, {
                method: "POST",
                headers: {
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                },
                body: JSON.stringify({ name: relationName }),
            });
            const result = await response.json();
            if (!response.ok || !result.success) {
                showRelationNotice(result?.message || "관계를 추가하지 못했습니다. 다시 확인해 주세요.", "error");
                relationAddInput.focus();
                relationAddInput.select();
                return;
            }

            const option = createModalRelationOption(result);
            syncInputRelationAdded(result);
            selectRelation(result.name);
            relationAddInput.value = "";
            showRelationNotice(
                result.existing ? "이미 있는 관계입니다." : (result.message || "관계가 추가되었습니다."),
                result.existing ? "error" : "success"
            );
            option?.querySelector("label")?.focus?.();
        } catch (error) {
            showRelationNotice("관계를 추가하는 중 문제가 발생했습니다. 다시 시도해 주세요.", "error");
        } finally {
            relationAddButton.disabled = false;
        }
    }

    async function confirmRelationDelete(options) {
        if (typeof window.showAppConfirm === "function") {
            return window.showAppConfirm(options);
        }
        return window.confirm(options.message);
    }

    async function deleteRelationFromModal(option) {
        const relationName = option?.dataset.relationName || "";
        const checkUrl = option?.dataset.checkUrl || "";
        const deleteUrl = option?.dataset.deleteUrl || "";
        if (!relationName || !checkUrl || !deleteUrl) {
            showRelationNotice("현재 이 관계를 삭제할 수 없습니다.", "error");
            return;
        }

        clearRelationNotice();
        try {
            const statusResponse = await fetch(checkUrl, { headers: { "Accept": "application/json" } });
            const statusResult = await statusResponse.json();
            if (!statusResponse.ok || !statusResult.success) {
                showRelationNotice(statusResult?.message || "현재 이 관계를 삭제할 수 없습니다.", "error");
                return;
            }

            const shouldDelete = await confirmRelationDelete({
                title: "관계를 삭제할까요?",
                message: statusResult.message,
                confirmText: "삭제",
                cancelText: "취소",
                danger: true,
            });
            if (!shouldDelete) return;

            const response = await fetch(deleteUrl, {
                method: "POST",
                headers: { "Accept": "application/json" },
            });
            const result = await response.json();
            if (!response.ok || !result.success) {
                showRelationNotice(result?.message || "현재 이 관계를 삭제할 수 없습니다.", "error");
                return;
            }

            const selectedRadio = option.querySelector(".desktop-edit-relation-radio");
            const selectedCustom = relationCompareKey(relationCustomInput?.value) === relationCompareKey(relationName);
            if (selectedRadio?.checked || selectedCustom) clearRelations();
            syncDeletedRelation(relationName);
            option.remove();
            showRelationNotice(result.message || `"${relationName}" 관계가 삭제되었습니다.`, "success");
        } catch (error) {
            showRelationNotice("관계를 삭제하는 중 문제가 발생했습니다. 다시 시도해 주세요.", "error");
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
        clearRelationNotice();
        setRelationManageMode(false);
        if (relationAddInput) relationAddInput.value = "";
        setSaving(false);
        modal.hidden = false;
        document.body.classList.add("desktop-edit-modal-open");
        window.setTimeout(() => nameInput?.focus(), 0);
    }

    function closeModal() {
        setRelationManageMode(false);
        clearError();
        clearRelationNotice();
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

    relationGrid?.addEventListener("click", (event) => {
        const deleteButton = event.target.closest("[data-edit-relation-delete]");
        if (deleteButton) {
            event.preventDefault();
            event.stopPropagation();
            deleteRelationFromModal(deleteButton.closest("[data-edit-relation-option]"));
            return;
        }
        if (isRelationManaging && event.target.closest("[data-edit-relation-option]")) {
            event.preventDefault();
            event.stopPropagation();
            return;
        }

        const option = event.target.closest("[data-edit-relation-option]");
        const radio = option?.querySelector(".desktop-edit-relation-radio");
        if (radio?.checked && event.target.closest("label")) {
            // No checked relation means the existing unclassified policy applies.
            event.preventDefault();
            clearRelations();
        }
    });

    relationGrid?.addEventListener("change", (event) => {
        const radio = event.target.closest(".desktop-edit-relation-radio");
        if (radio?.checked) {
            if (relationCustomInput) relationCustomInput.value = "";
            if (customRelationNote) {
                customRelationNote.hidden = true;
                customRelationNote.textContent = "";
            }
        }
    });

    relationAddButton?.addEventListener("click", addRelationFromModal);
    relationAddInput?.addEventListener("keydown", (event) => {
        if (event.key !== "Enter" || event.isComposing || event.keyCode === 229) return;
        event.preventDefault();
        addRelationFromModal();
    });
    relationManageButton?.addEventListener("click", () => {
        setRelationManageMode(!isRelationManaging);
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
