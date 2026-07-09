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
        if (!event.target.closest(".relation-button")) return;
        focusNext(memoInput);
    });

    document.addEventListener("touchend", (event) => {
        if (!event.target.closest(".relation-button")) return;
        focusNext(memoInput);
    });

    if (window.__eventInputSavedNo && nameInput) {
        focusNext(nameInput);
    }

    submitButton?.addEventListener("focus", () => {
        normalizeTicketValue();
    });
})();
