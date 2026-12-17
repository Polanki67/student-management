document.addEventListener("click", (event) => {
    const target = event.target.closest(".button, .logout-button");
    if (!target || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
        return;
    }

    const bounds = target.getBoundingClientRect();
    const ripple = document.createElement("span");
    const diameter = Math.max(bounds.width, bounds.height);
    ripple.className = "click-ripple";
    ripple.style.width = `${diameter}px`;
    ripple.style.height = `${diameter}px`;
    ripple.style.left = `${event.clientX - bounds.left - diameter / 2}px`;
    ripple.style.top = `${event.clientY - bounds.top - diameter / 2}px`;
    target.append(ripple);
    ripple.addEventListener("animationend", () => ripple.remove(), { once: true });
});
