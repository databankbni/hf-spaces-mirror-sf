// =========================
// KURDOVA SCRIPT
// =========================

// ---------- Local Storage ----------

let cart = JSON.parse(localStorage.getItem("cart")) || [];
let wishlist = JSON.parse(localStorage.getItem("wishlist")) || [];

// ---------- Counters ----------

function updateCartCount() {
    const cartCount = document.getElementById("cart-count");
    if (cartCount) {
        cartCount.innerText = cart.length;
    }
}

function updateWishlistCount() {
    const wishlistCount = document.getElementById("wishlist-count");
    if (wishlistCount) {
        wishlistCount.innerText = wishlist.length;
    }
}

updateCartCount();
updateWishlistCount();
// =========================
// WISHLIST
// =========================

const wishlistButtons = document.querySelectorAll(".wishlist-btn");

wishlistButtons.forEach(button => {

    const product = {
        title: button.dataset.title,
        image: button.dataset.image
    };

    // ئەگەر پێشتر هەبوو
    if (wishlist.find(item => item.title === product.title)) {
        button.classList.add("active");
        button.innerHTML = '<i class="fa-solid fa-heart"></i>';
    }

    button.addEventListener("click", () => {

        const index = wishlist.findIndex(
            item => item.title === product.title
        );

        if (index === -1) {

            wishlist.push(product);

            button.classList.add("active");
            button.innerHTML = '<i class="fa-solid fa-heart"></i>';

        } else {

            wishlist.splice(index, 1);

            button.classList.remove("active");
            button.innerHTML = '<i class="fa-regular fa-heart"></i>';

        }

        localStorage.setItem(
            "wishlist",
            JSON.stringify(wishlist)
        );

        updateWishlistCount();

    });

});
// =========================
// CART
// =========================

<button
class="cart-btn"
data-title="ROYAL RUBY"
data-price="350000"
data-image="A0FBC9AE-A445-4A55-927A-5DC420131713.png"
data-size="S">
🛒 Add to Cart
</button>

cartButtons.forEach(button => {

    button.addEventListener("click", (e) => {

        e.preventDefault();

        const product = {
            title: button.dataset.title,
            price: button.dataset.price,
            image: button.dataset.image,
            size: button.dataset.size || "Default",
            quantity: 1
        };

        cart.push(product);

        localStorage.setItem("cart", JSON.stringify(cart));

        updateCartCount();

        alert("🛒 Added to Cart");

    });

});
// =========================
// SEARCH
// =========================

const searchInput = document.getElementById("searchInput");

if (searchInput) {

    searchInput.addEventListener("keyup", function () {

        const value = this.value.toLowerCase();

        document.querySelectorAll(".collection-card").forEach(card => {

            const title = card.querySelector("h3").innerText.toLowerCase();

            if (title.includes(value)) {
                card.style.display = "block";
            } else {
                card.style.display = "none";
            }

        });

    });

}

// =========================
// SLIDER
// =========================

const slides = document.querySelectorAll(".slide");
const next = document.querySelector(".next");
const prev = document.querySelector(".prev");

if (slides.length > 0 && next && prev) {

    let current = 0;

    function showSlide(index) {

        slides.forEach(slide => {
            slide.classList.remove("active");
        });

        slides[index].classList.add("active");

    }

    next.addEventListener("click", () => {

        current++;

        if (current >= slides.length) {
            current = 0;
        }

        showSlide(current);

    });

    prev.addEventListener("click", () => {

        current--;

        if (current < 0) {
            current = slides.length - 1;
        }

        showSlide(current);

    });

}
// =========================
// LOGIN MODAL
// =========================

const loginBtn = document.getElementById("loginBtn");
const loginModal = document.getElementById("loginModal");
const closeModal = document.getElementById("closeModal");

if (loginBtn && loginModal && closeModal) {

    loginBtn.addEventListener("click", () => {
        loginModal.style.display = "flex";
    });

    closeModal.addEventListener("click", () => {
        loginModal.style.display = "none";
    });

    window.addEventListener("click", (e) => {
        if (e.target === loginModal) {
            loginModal.style.display = "none";
        }
    });

}

// =========================
// PRODUCT QUANTITY
// =========================

let quantityCount = 1;

const quantity = document.getElementById("quantity");
const total = document.getElementById("total");

if (quantity && total) {

    const price = 350000;

    const plus = document.getElementById("plus");
    const minus = document.getElementById("minus");

    if (plus) {

        plus.addEventListener("click", () => {

            quantityCount++;

            quantity.innerText = quantityCount;
            total.innerText =
                (price * quantityCount).toLocaleString() + " IQD";

        });

    }

    if (minus) {

        minus.addEventListener("click", () => {

            if (quantityCount > 1) {

                quantityCount--;

                quantity.innerText = quantityCount;
                total.innerText =
                    (price * quantityCount).toLocaleString() + " IQD";

            }

        });

    }

}