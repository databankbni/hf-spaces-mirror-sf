document.addEventListener("DOMContentLoaded", () => {
    const reveals = document.querySelectorAll(".reveal");

    const observer = new IntersectionObserver(
        (entries) => {
            entries.forEach((entry, index) => {
                if (entry.isIntersecting) {
                    setTimeout(() => {
                        entry.target.classList.add("visible");
                    }, index * 100);
                    observer.unobserve(entry.target);
                }
            });
        },
        { threshold: 0.1, rootMargin: "0px 0px -50px 0px" }
    );

    reveals.forEach((el) => observer.observe(el));

    const form = document.getElementById("contact-form");
    form.addEventListener("submit", async (e) => {
        e.preventDefault();

        const btn = form.querySelector(".btn-submit");
        const originalText = btn.textContent;
        btn.textContent = "Sending...";
        btn.disabled = true;

        const data = {
            name: form.querySelector("#name").value,
            email: form.querySelector("#email").value,
            message: form.querySelector("#message").value,
        };

        try {
            const res = await fetch("/api/contact", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(data),
            });

            const result = await res.json();

            if (res.ok) {
                showToast(result.success, "success");
                form.reset();
            } else {
                showToast(result.error, "error");
            }
        } catch {
            showToast("Something went wrong. Please try again.", "error");
        } finally {
            btn.textContent = originalText;
            btn.disabled = false;
        }
    });
});

function showToast(message, type) {
    const toast = document.getElementById("toast");
    toast.textContent = message;
    toast.className = `toast ${type} show`;

    setTimeout(() => {
        toast.classList.remove("show");
    }, 4000);
}
