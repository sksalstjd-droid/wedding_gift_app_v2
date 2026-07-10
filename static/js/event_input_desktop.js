(() => {
    const isDesktopInput = window.matchMedia(
        "(min-width: 1200px) and (hover: hover) and (pointer: fine)"
    ).matches;

    if (!isDesktopInput) return;

    const form = document.getElementById("giftInputForm");
    if (!form) return;

    const nameInput = document.getElementById("name");
    const amountInput = document.getElementById("amount_man");
    const ticketInput = document.getElementById("meal_ticket_count");
    const memoInput = document.getElementById("memo");
    const submitButton = form.querySelector(".primary-submit-button");
    const relationManageButton = document.getElementById("relationManageButton");
    const relationButtonsContainer = document.querySelector(".compact-relation-buttons");
    let isRelationManaging = false;

    function setTabExcluded(selector) {
        document.querySelectorAll(selector).forEach((element) => {
            element.tabIndex = -1;
        });
    }

    function normalizeTicketValue() {
        if (!ticketInput) return;
        const value = parseInt(ticketInput.value || "0", 10);
        ticketInput.value = String(Number.isInteger(value) && value >= 0 ? value : 0);
    }

    function focusNext(target) {
        window.setTimeout(() => target?.focus(), 0);
    }

    function shouldIgnoreEnter(event) {
        return event.key !== "Enter" || event.isComposing || event.keyCode === 229;
    }

    function submitFromInput(event) {
        if (shouldIgnoreEnter(event)) return;
        event.preventDefault();
        normalizeTicketValue();
        form.requestSubmit();
    }

    setTabExcluded([
        "#envelopePrefix",
        "input[name='side']",
        ".quick-amount-btn",
        ".ticket-btn",
        "[data-relation-help-button]",
        "input[name='relation_preset']",
        ".relation-add-button",
        ".relation-manage-button",
        ".relation-delete-mark",
        ".input-side-panel .recent-card .recent-pc-action-button",
    ].join(","));

    if (ticketInput) {
        ticketInput.readOnly = false;
        ticketInput.tabIndex = 0;
        ticketInput.addEventListener("input", () => {
            ticketInput.value = ticketInput.value.replace(/[^\d]/g, "");
        });
        ticketInput.addEventListener("blur", normalizeTicketValue);
    }

    if (memoInput) {
        memoInput.tabIndex = 0;
    }

    [nameInput, amountInput, ticketInput, memoInput].forEach((input) => {
        input?.addEventListener("keydown", submitFromInput);
    });

    document.addEventListener("mouseup", (event) => {
        if (isRelationManaging) return;
        if (!event.target.closest(".relation-button")) return;
        focusNext(memoInput);
    });

    document.addEventListener("touchend", (event) => {
        if (isRelationManaging) return;
        if (!event.target.closest(".relation-button")) return;
        focusNext(memoInput);
    });

    function relationLabels() {
        return Array.from(document.querySelectorAll(".relation-button"));
    }

    function ensureRelationDeleteMarks() {
        relationLabels().forEach((label) => {
            if (label.querySelector(".relation-delete-mark")) return;
            const mark = document.createElement("span");
            mark.className = "relation-delete-mark";
            mark.textContent = "×";
            mark.setAttribute("aria-hidden", "true");
            mark.tabIndex = -1;
            label.appendChild(mark);
        });
    }

    function setRelationManageMode(enabled) {
        isRelationManaging = enabled;
        form.classList.toggle("is-relation-managing", enabled);
        if (relationManageButton) {
            relationManageButton.textContent = enabled ? "완료" : "관리";
            relationManageButton.setAttribute("aria-pressed", enabled ? "true" : "false");
        }
        if (enabled) ensureRelationDeleteMarks();
    }

    relationManageButton?.addEventListener("click", () => {
        setRelationManageMode(!isRelationManaging);
    });

    relationButtonsContainer?.addEventListener("mousedown", (event) => {
        if (!isRelationManaging || !event.target.closest(".relation-button")) return;
        event.preventDefault();
        event.stopImmediatePropagation();
    }, true);

    relationButtonsContainer?.addEventListener("mouseup", (event) => {
        if (!isRelationManaging) return;
        const label = event.target.closest(".relation-button");
        if (!label) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        if (!event.target.closest(".relation-delete-mark")) return;
        window.__eventInputDeleteRelation?.(label);
    }, true);

    relationButtonsContainer?.addEventListener("click", (event) => {
        if (!isRelationManaging || !event.target.closest(".relation-button")) return;
        event.preventDefault();
        event.stopImmediatePropagation();
    }, true);

    if (relationButtonsContainer) {
        const observer = new MutationObserver(() => {
            if (isRelationManaging) ensureRelationDeleteMarks();
        });
        observer.observe(relationButtonsContainer, { childList: true });
    }

    if (window.__eventInputSavedNo && nameInput) {
        focusNext(nameInput);
    }

    submitButton?.addEventListener("focus", () => {
        normalizeTicketValue();
    });
})();
