const registerForm = document.getElementById("registerForm");

registerForm.addEventListener("submit", function (e) {

    e.preventDefault();

    const name = document.getElementById("name").value;
    const email = document.getElementById("email").value;
    const phone = document.getElementById("phone").value;
    const password = document.getElementById("password").value;
    const confirmPassword = document.getElementById("confirmPassword").value;

    if (password !== confirmPassword) {

        alert("❌ Passwords do not match");
        return;

    }

    const user = {
        name,
        email,
        phone,
        password
    };

    localStorage.setItem("user", JSON.stringify(user));

    alert("✅ Account Created Successfully");

    window.location.href = "login.html";

});