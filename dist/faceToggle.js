// Magnetic glass button interaction adapted from ITomPoland/ui-components:
// https://github.com/ITomPoland/ui-components/tree/master/components/buttons/magnetic-glass-button
const initFaceGenerator = () => {
    const toggle = document.querySelector(".face-generator-toggle");
    const face = document.getElementById("face-generator");
    const stage = document.querySelector(".face-generator-stage");
    const text = toggle?.querySelector(".t-text");

    if (!toggle || !face || !stage) return;

    toggle.addEventListener("click", () => {
        const isOpen = stage.classList.toggle("is-open");
        face.toggleAttribute("hidden", !isOpen);
        toggle.setAttribute("aria-expanded", String(isOpen));
        if (text) text.textContent = isOpen ? "a fun button" : "Try the silly face generator";

        if (!isOpen) {
            toggle.style.transform = "translate3d(0, 0, 0)";
            document.getElementById("liveInput")?.blur();
        } else {
            document.getElementById("liveInput")?.focus({ preventScroll: true });
        }
    });

    document.querySelectorAll(".t-glass-btn").forEach((button) => {
        const text = button.querySelector(".t-text");
        const border = button.querySelector(".t-border-rect");
        let pullX = 0;
        let pullY = 0;
        let buttonReturn;
        let textReturn;

        const syncBorder = () => {
            if (!border) return;
            const rect = button.getBoundingClientRect();
            const perimeter = (rect.width + rect.height) * 2;
            border.style.strokeDasharray = perimeter;
            if (!button.matches(":hover")) border.style.strokeDashoffset = perimeter;
        };

        button.addEventListener("mouseenter", syncBorder);
        button.addEventListener("pointermove", (event) => {
            buttonReturn?.cancel();
            textReturn?.cancel();

            const rect = button.getBoundingClientRect();
            const x = event.clientX - rect.left;
            const y = event.clientY - rect.top;
            button.style.setProperty("--mx", `${x}px`);
            button.style.setProperty("--my", `${y}px`);

            pullX = (x - rect.width / 2) * 0.45;
            pullY = (y - rect.height / 2) * 0.45;
            button.style.transform = `translate3d(${pullX}px, ${pullY}px, 0)`;
            if (text) text.style.transform = `translate3d(${pullX * 0.45}px, ${pullY * 0.45}px, 0)`;
        });

        button.addEventListener("mouseleave", () => {
            if (border) border.style.strokeDashoffset = border.style.strokeDasharray;

            const buttonStart = `translate3d(${pullX}px, ${pullY}px, 0)`;
            const textStart = `translate3d(${pullX * 0.45}px, ${pullY * 0.45}px, 0)`;
            const buttonOvershoot = `translate3d(${pullX * -0.12}px, ${pullY * -0.12}px, 0)`;
            const textOvershoot = `translate3d(${pullX * -0.055}px, ${pullY * -0.055}px, 0)`;

            buttonReturn = button.animate([
                { transform: buttonStart, offset: 0 },
                { transform: buttonOvershoot, offset: 0.58 },
                { transform: `translate3d(${pullX * 0.05}px, ${pullY * 0.05}px, 0)`, offset: 0.78 },
                { transform: "translate3d(0, 0, 0)", offset: 1 }
            ], { duration: 720, easing: "cubic-bezier(0.22, 1, 0.36, 1)", fill: "forwards" });

            if (text) {
                textReturn = text.animate([
                    { transform: textStart, offset: 0 },
                    { transform: textOvershoot, offset: 0.58 },
                    { transform: `translate3d(${pullX * 0.0225}px, ${pullY * 0.0225}px, 0)`, offset: 0.78 },
                    { transform: "translate3d(0, 0, 0)", offset: 1 }
                ], { duration: 720, easing: "cubic-bezier(0.22, 1, 0.36, 1)", fill: "forwards" });
            }

            buttonReturn.finished.then(() => {
                button.style.transform = "translate3d(0, 0, 0)";
                pullX = 0;
                pullY = 0;
            }).catch(() => {});
        });

        window.addEventListener("resize", syncBorder);
    });
};

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initFaceGenerator);
} else {
    initFaceGenerator();
}
