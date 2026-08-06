const checkoutItems = document.getElementById("checkout-items");
const grandTotal = document.getElementById("grand-total");

const cart = JSON.parse(localStorage.getItem("cart")) || [];

let total = 0;

cart.forEach(product => {

    const price = parseInt(product.price.replace(/[^0-9]/g, ""));

    total += price * product.quantity;

    checkoutItems.innerHTML += `
        <div class="checkout-card">
            <img src="${product.image}" width="80">

            <div>
                <h3>${product.title}</h3>

                <p>📏 Size: ${product.size}</p>

                <p>🔢 Quantity: ${product.quantity}</p>

                <p>${product.price}</p>
            </div>
        </div>
    `;
});

grandTotal.innerHTML = `💰 Total: ${total.toLocaleString()} IQD`;