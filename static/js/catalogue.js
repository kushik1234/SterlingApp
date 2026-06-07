/**
 * catalogue.js — Vanilla JS Cart Manager
 * ========================================
 * Manages the client-side shopping cart on the catalogue page.
 * No framework, no libraries — pure DOM manipulation and fetch().
 *
 * Architecture decision: why client-side state instead of server sessions?
 *   A cart is inherently transient UI state — it changes on every click.
 *   Storing it server-side would mean a database round-trip per item
 *   add/remove. Keeping it in a plain JS object and only hitting the
 *   server on "Place Order" is simpler, faster, and mirrors what
 *   Odoo's website/sale module does with its cart session.
 *
 * Cart data structure:
 *   items = {
 *     [product_id]: {
 *       id:        number,
 *       name:      string,
 *       unitPrice: number,
 *       quantity:  number
 *     }
 *   }
 */

const Cart = (function () {

  // Private state — the cart lives in this plain object.
  // Wrapping it in an IIFE (Immediately Invoked Function Expression) keeps
  // the state private and only exposes the methods we want to be public.
  let items = {};


  // ── Private helpers ──────────────────────────────────────────────

  /**
   * Calculate the total number of line items (unique products) in the cart.
   * @returns {number}
   */
  function itemCount() {
    return Object.keys(items).length;
  }

  /**
   * Calculate the cart subtotal across all line items.
   * @returns {number}
   */
  function subtotal() {
    return Object.values(items).reduce(
      (sum, item) => sum + item.unitPrice * item.quantity,
      0
    );
  }

  /**
   * Re-render the entire cart UI from the current `items` state.
   * This is a "full redraw" approach — simple and correct.
   * For a cart with 10-20 items max, this is more than fast enough.
   * A framework like React would do this with a virtual DOM diff;
   * we just replace the innerHTML directly.
   */
  function render() {
    const cartItemsEl  = document.getElementById('cart-items');
    const cartFooterEl = document.getElementById('cart-footer');
    const cartCountEl  = document.getElementById('cart-count');
    const cartTotalEl  = document.getElementById('cart-total');

    if (!cartItemsEl) return;

    const count = itemCount();

    // Update the item count label in the cart header
    cartCountEl.textContent = count === 0 ? '0 items'
      : count === 1 ? '1 item'
      : `${count} items`;

    // Show/hide the footer (totals + place order button)
    cartFooterEl.style.display = count > 0 ? 'block' : 'none';

    // Update the subtotal display
    cartTotalEl.textContent = `$${subtotal().toFixed(2)}`;

    if (count === 0) {
      cartItemsEl.innerHTML =
        '<p class="cart-empty">Your order is empty.<br>Add products from the catalogue.</p>';
      return;
    }

    // Build the cart line items HTML
    // Using innerHTML here is safe — all values come from our own data,
    // not from user input that could contain malicious HTML.
    cartItemsEl.innerHTML = Object.values(items).map(item => `
      <div class="cart-item">
        <div class="cart-item-name">${item.name}</div>
        <span class="cart-item-qty">×${item.quantity}</span>
        <span class="cart-item-price">$${(item.unitPrice * item.quantity).toFixed(2)}</span>
        <button class="cart-item-remove"
                onclick="Cart.removeItem(${item.id})"
                aria-label="Remove ${item.name}">×</button>
      </div>
    `).join('');
  }


  // ── Public API ───────────────────────────────────────────────────

  /**
   * Add a product to the cart, or increment its quantity if already present.
   *
   * @param {number} productId  - The product's database ID
   * @param {string} name       - Display name (already loaded on the page)
   * @param {number} unitPrice  - Price per unit at time of adding
   */
  function addItem(productId, name, unitPrice) {
    // Read the quantity input next to this product's "Add" button
    const qtyInput = document.getElementById(`qty-${productId}`);
    const qty = qtyInput ? Math.max(1, parseInt(qtyInput.value) || 1) : 1;

    if (items[productId]) {
      // Product already in cart — add to existing quantity
      items[productId].quantity += qty;
    } else {
      // New cart line item
      items[productId] = {
        id:        productId,
        name:      name,
        unitPrice: unitPrice,
        quantity:  qty
      };
    }

    render();
    showToast(`${name} added to order`);
  }

  /**
   * Remove a product entirely from the cart.
   * @param {number} productId
   */
  function removeItem(productId) {
    const name = items[productId]?.name || 'Item';
    delete items[productId];
    render();
    showToast(`${name} removed`);
  }

  /**
   * Empty the cart completely.
   */
  function clear() {
    items = {};
    render();
  }

  /**
   * Send the current cart to the Flask API and create an order in the database.
   *
   * Uses the Fetch API with JSON — this is the modern equivalent of an
   * XMLHttpRequest (XHR). The server expects:
   *   POST /api/place-order
   *   Content-Type: application/json
   *   Body: { items: [...], notes: "..." }
   *
   * The server validates stock, writes the order + line items to SQLite,
   * and returns { success: true, order_id: N } or { success: false, error: "..." }.
   */
  async function placeOrder() {
    if (itemCount() === 0) {
      showToast('Your cart is empty', 'error');
      return;
    }

    const btn   = document.getElementById('place-order-btn');
    const notes = document.getElementById('order-notes')?.value || '';

    // Disable the button while the request is in flight to prevent double-submit
    btn.disabled    = true;
    btn.textContent = 'Placing order…';

    // Build the payload — map our internal state into the API's expected shape
    const payload = {
      items: Object.values(items).map(item => ({
        product_id: item.id,
        quantity:   item.quantity
      })),
      notes: notes.trim()
    };

    try {
      const response = await fetch('/api/place-order', {
        method:  'POST',
        headers: { 'Content-Type': 'application/json' },
        body:    JSON.stringify(payload)
      });

      const data = await response.json();

      if (data.success) {
        // Success — show the modal with a link to the new order
        const modal    = document.getElementById('order-modal');
        const msgEl    = document.getElementById('modal-message');
        const linkEl   = document.getElementById('modal-link');

        msgEl.textContent = `Order #${String(data.order_id).padStart(4, '0')} has been received and is pending confirmation.`;
        linkEl.href       = `/portal/order/${data.order_id}`;

        modal.style.display = 'flex';
        clear(); // Reset the cart
      } else {
        showToast(data.error || 'Could not place order', 'error');
        btn.disabled    = false;
        btn.textContent = 'Place Order';
      }

    } catch (err) {
      // Network failure or JSON parse error
      showToast('Network error — please try again', 'error');
      btn.disabled    = false;
      btn.textContent = 'Place Order';
    }
  }

  // Return the public interface
  return { addItem, removeItem, clear, placeOrder };

})();

// Make Cart available globally for the onclick handlers in the template
window.Cart = Cart;
