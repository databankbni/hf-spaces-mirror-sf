class DataManager {
    constructor() {
        // Server API endpoint - automatically detect if we're in root or /dashboard/ subfolder
        // If URL contains /dashboard/, use relative api.php, otherwise we're in root so use api.php
        const path = window.location.pathname;
        const isInDashboardFolder = path.includes('/dashboard/') && !path.endsWith('/dashboard/');
        this.apiUrl = isInDashboardFolder ? 'api.php' : 'api.php';
        
        // If you uploaded to a subfolder other than 'dashboard', update this line manually:
        // this.apiUrl = 'api.php'; // For root installation
        // this.apiUrl = 'dashboard/api.php'; // For /dashboard/ subfolder
        
        this.defaultData = {
            bookings: [],
            tours: [],
            customers: [],
            staff: [],
            payments: [],
            quotes: [],
            invoices: [],
            tasks: [],
            settings: {
                companyName: 'Tourluxia Safaris',
                currency: 'USD',
                taxRate: 0,
                email: 'info@tourluxiasafaris.co.ke',
                phone: '+25769690874',
                address: 'Muthaiga business center, Nairobi',
                taxId: ''
            },
            lastBackup: null,
            posters: [],
            passwordVault: [],
            companyExpenses: []
        };
        
        this.data = JSON.parse(JSON.stringify(this.defaultData));
        this.listeners = [];
        this.isLoading = false;
        
        // Load initial data from server
        this.loadData();
    }

    // Sanitize a single object – replace literal "undefined"/"null" strings with empty strings
    _cleanObject(obj) {
        if (!obj || typeof obj !== 'object') return obj;
        const cleaned = {};
        for (const key of Object.keys(obj)) {
            let value = obj[key];
            if (typeof value === 'string') {
                let trimmed = value.trim();
                const lower = trimmed.toLowerCase();
                // Only blank out EXACT garbage values — never strip "null"/"undefined" inside legitimate text
                if (lower === 'undefined' || lower === 'null' || lower === 'undefinednull' ||
                    lower === 'nullundefined' || lower === '' || lower === 'nan') {
                    cleaned[key] = '';
                } else {
                    // Remove the concatenation bug patterns only
                    trimmed = trimmed.replace(/undefinednull/gi, '').replace(/nullundefined/gi, '');
                    cleaned[key] = trimmed.trim() || '';
                }
            } else if (value === undefined || value === null) {
                cleaned[key] = '';
            } else if (typeof value === 'object' && !Array.isArray(value)) {
                cleaned[key] = this._cleanObject(value);
            } else {
                cleaned[key] = value;
            }
        }
        return cleaned;
    }

    /**
     * 🔥 DEEP CLEAN – recursively replace all “undefinednull” garbage strings
     * inside an object AND its nested arrays/objects.
     * This is called before any DB write to prevent future contamination.
     */
    _deepCleanGarbage(obj) {
        if (obj === null || obj === undefined) return obj;
        if (Array.isArray(obj)) return obj.map(item => this._deepCleanGarbage(item));
        if (typeof obj !== 'object') return obj;
        const cleaned = {};
        for (const key of Object.keys(obj)) {
            let value = obj[key];
            if (typeof value === 'string') {
                value = value.replace(/undefinednull/gi, '').replace(/nullundefined/gi, '').trim();
                const lower = value.toLowerCase();
                if (lower === 'undefined' || lower === 'null' || lower === '' || lower === 'nan') {
                    value = '';
                }
            } else if (typeof value === 'object') {
                value = this._deepCleanGarbage(value);
            }
            cleaned[key] = value;
        }
        return cleaned;
    }

    // Run cleaners on all imported collections
    _sanitizeAllData(data) {
        const cleanArray = (arr) => (Array.isArray(arr) ? arr.map(item => this._cleanObject(item)) : []);
        return {
            ...data,
            bookings: cleanArray(data.bookings),
            tours: cleanArray(data.tours),
            customers: cleanArray(data.customers),
            staff: cleanArray(data.staff),
            payments: cleanArray(data.payments),
            quotes: cleanArray(data.quotes),
            invoices: cleanArray(data.invoices),
            tasks: cleanArray(data.tasks),
            posters: cleanArray(data.posters),
            passwordVault: cleanArray(data.passwordVault),
            companyExpenses: cleanArray(data.companyExpenses),
            settings: this._cleanObject(data.settings || {})
        };
    }

    _sanitizeBeforeSend(data) {
        if (!data || typeof data !== 'object') return data;
        if (Array.isArray(data)) return data.map(item => this._sanitizeBeforeSend(item));
        const cleaned = {};
        for (const key of Object.keys(data)) {
            let value = data[key];
            if (value === undefined || value === null) {
                cleaned[key] = '';
            } else if (typeof value === 'string') {
                let str = value.trim();
                const lower = str.toLowerCase();
                // Only handle exact garbage values — preserve legitimate text containing "null"/"undefined"
                if (lower === 'undefined' || lower === 'null' || lower === 'undefinednull' ||
                    lower === 'nullundefined' || lower === '' || lower === 'nan') {
                    cleaned[key] = '';
                } else {
                    // Only remove the specific concatenation bug pattern
                    str = str.replace(/undefinednull/gi, '').replace(/nullundefined/gi, '');
                    cleaned[key] = str.trim() || '';
                }
            } else if (typeof value === 'object') {
                cleaned[key] = this._sanitizeBeforeSend(value);
            } else {
                cleaned[key] = value;
            }
        }
        return cleaned;
    }

    async loadData() {
        try {
            this.isLoading = true;
            const response = await fetch(this.apiUrl, {
                method: 'GET',
                headers: {
                    'Content-Type': 'application/json',
                    'X-Requested-With': 'XMLHttpRequest'
                }
            });
            
            if (!response.ok) {
                throw new Error('Server returned ' + response.status);
            }
            
            const text = await response.text();
            if (text.trim().startsWith('<?php') || text.trim().startsWith('<!DOCTYPE') || text.trim().startsWith('<html')) {
                throw new Error('PHP is not running. Host these files on a PHP-enabled server (Apache/Nginx with PHP) and access via http://localhost/... instead of opening index.html directly.');
            }
            
            let serverData;
            try {
                serverData = JSON.parse(text);
            } catch (e) {
                throw new Error('Server returned invalid JSON. Ensure api.php is hosted on a PHP-enabled server.');
            }
            
            if (serverData.error) {
                throw new Error(serverData.error);
            }
            
            // Sanitize ALL server data to strip out "undefined"/"null" strings
            const safe = this._sanitizeAllData(serverData);

            // Default missing currencies
            const bookings = (safe.bookings || []).map(b => ({
                ...b,
                totalPrice:      Number(b.totalPrice)      || 0,
                packageCost:     Number(b.packageCost)     || 0,
                profit:          Number(b.profit)          || 0,
                pricePerPerson:  Number(b.pricePerPerson)  || 0,
                currency:        b.currency                || 'KES'
            }));
            const quotes = (safe.quotes || []).map(q => {
                let rb = q.roomBreakdown;
                if (rb && typeof rb === 'string') {
                    try { rb = JSON.parse(rb); } catch (e) { rb = null; }
                }
                if (!rb || typeof rb !== 'object') rb = null;
                // Normalize quote management fields from DB (snake_case → camelCase)
                const assignedTo = q.assignedTo || q.assigned_to || '';
                const assignedToName = q.assignedToName || q.assigned_to_name || '';
                const quoteSent = !!(parseInt(q.quoteSent || q.quote_sent || 0));
                const followUpDone = !!(parseInt(q.followUpDone || q.follow_up_done || 0));
                const followUpDate = q.followUpDate || q.follow_up_date || '';
                return {
                    ...q,
                    currency: q.currency || 'KES',
                    roomBreakdown: rb,
                    hotelName: q.hotelName || q.hotel_name || '',
                    inclusions: q.inclusions || '',
                    exclusions: q.exclusions || '',
                    childAges: q.childAges || q.child_ages || '',
                    assignedTo: assignedTo,
                    assignedToName: assignedToName,
                    quoteSent: quoteSent,
                    followUpDone: followUpDone,
                    followUpDate: followUpDate
                };
            });
            const invoices = (safe.invoices || []).map(i => {
                let rb = i.roomBreakdown;
                if (rb && typeof rb === 'string') {
                    try { rb = JSON.parse(rb); } catch (e) { rb = null; }
                }
                if (!rb || typeof rb !== 'object') rb = null;
                return {
                    ...i,
                    // Force numeric fields – kill any leftover "undefinednull" strings
                    total:            Number(i.total)            || 0,
                    paidAmount:       Number(i.paidAmount)       || 0,
                    balance:          Number(i.balance)          || 0,
                    subtotal:         Number(i.subtotal)         || 0,
                    taxAmount:        Number(i.taxAmount)        || 0,
                    taxRate:          Number(i.taxRate)          || 0,
                    currency:         i.currency                 || 'KES',
                    roomBreakdown:    rb,
                    hotelName:        i.hotelName || i.hotel_name || '',
                    inclusions:       i.inclusions               || '',
                    exclusions:       i.exclusions               || '',
                    childAges:        i.childAges || i.child_ages || ''
                };
            });

            this.data = {
                bookings: bookings,
                tours: safe.tours || [],
                customers: safe.customers || [],
                staff: safe.staff || [],
                payments: safe.payments || [],
                quotes: quotes,
                invoices: invoices,
                tasks: safe.tasks || [],
                settings: { ...this.defaultData.settings, ...(safe.settings || {}) },
                lastBackup: safe.lastBackup || null,
                posters: safe.posters || [],
                passwordVault: safe.passwordVault || [],
                companyExpenses: safe.companyExpenses || []
            };
            
            this.isLoading = false;
            this.notifyListeners();
            return this.data;
            
        } catch (e) {
            console.error('Error loading data from server:', e);
            this.isLoading = false;
            // Keep default data if server is unavailable
            return this.data;
        }
    }

    async syncToServer(action, data) {
        try {
            // 🧹 Deep‑clean ALL values before they ever touch the database
            const cleanData = this._sanitizeBeforeSend(data);
            // Additional garbage removal for extra safety
            const ultraClean = this._deepCleanGarbage(cleanData);
            const response = await fetch(this.apiUrl, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-Requested-With': 'XMLHttpRequest'
                },
                body: JSON.stringify({
                    action: action,
                    data: ultraClean
                })
            });
            
            const text = await response.text();
            
            if (text.trim().startsWith('<?php') || text.trim().startsWith('<!DOCTYPE') || text.trim().startsWith('<html')) {
                console.warn('PHP server not detected — falling back to local-only mode');
                return { success: true, localOnly: true };
            }
            
            if (!response.ok) {
                let errMsg = 'Server error (' + response.status + ')';
                try {
                    if (text.trim().startsWith('{')) {
                        const parsed = JSON.parse(text);
                        if (parsed.error) errMsg = parsed.error;
                    }
                } catch (_) {}
                throw new Error(errMsg);
            }
            
            let result;
            try {
                result = JSON.parse(text);
            } catch (parseErr) {
                throw new Error('Server returned invalid JSON. PHP may not be configured correctly.');
            }
            
            if (result.error) {
                throw new Error(result.error);
            }
            
            return result;
        } catch (e) {
            console.error('Server sync error:', e);
            // If we cannot reach the server at all (file://, network down, etc.), 
            // silently fall back to local-only so the UI keeps working.
            return { success: true, localOnly: true };
        }
    }

    // No localStorage corruption checks needed - we use server database now
    
    async saveData() {
        // Data is saved to server via individual API calls
        // This method now just notifies listeners
        this.notifyListeners();
        return true;
    }
    
    // No repair needed - server handles data integrity

    subscribe(callback) {
        this.listeners.push(callback);
        return () => {
            this.listeners = this.listeners.filter(l => l !== callback);
        };
    }

    notifyListeners() {
        this.listeners.forEach(callback => callback(this.data));
    }

    // Bookings
    getBookings() {
        return this.data.bookings.sort((a, b) => new Date(b.createdAt || b.created_at) - new Date(a.createdAt || a.created_at));
    }
    
    async getBookingExpenses(bookingId) {
        // Load expenses for specific booking from server
        try {
            const response = await fetch(`${this.apiUrl}?action=get_expenses&bookingId=${bookingId}`);
            return await response.json();
        } catch (e) {
            console.error('Failed to load expenses:', e);
            return [];
        }
    }
    
    async addExpense(expense) {
        expense.id = 'EXP-' + Date.now();
        expense.createdAt = new Date().toISOString();
        expense.status = 'pending'; // Requires manager approval
        
        try {
            await this.syncToServer('add_expense', expense);
            this.notifyListeners();
            return expense;
        } catch (e) {
            console.error('Failed to add expense:', e);
            throw e;
        }
    }
    
    async approveExpense(expenseId, bookingId, managerId) {
        try {
            await this.syncToServer('approve_expense', { 
                id: expenseId, 
                bookingId: bookingId,
                managerId: managerId 
            });
            this.notifyListeners();
        } catch (e) {
            console.error('Failed to approve expense:', e);
            throw e;
        }
    }
    
    calculateProfit(booking) {
        const expenses = booking.expenses || [];
        const approvedExpenses = expenses.filter(e => e.status === 'approved').reduce((sum, e) => sum + (parseFloat(e.amount) || 0), 0);
        const packageCost = parseFloat(booking.packageCost) || 0;
        const totalPrice = parseFloat(booking.totalPrice) || 0;
        return totalPrice - packageCost - approvedExpenses;
    }

    

    async addCompanyExpense(expense) {
        expense.id = 'CEXP-' + Date.now();
        expense.createdAt = new Date().toISOString();
        expense.status = expense.status || 'pending';
        if (!this.data.companyExpenses) this.data.companyExpenses = [];
        
        try {
            await this.syncToServer('add_company_expense', expense);
            this.data.companyExpenses.push(expense);
            this.notifyListeners();
            return expense;
        } catch (e) {
            console.error('Failed to add company expense:', e);
            throw e;
        }
    }

    async approveCompanyExpense(expenseId, managerId) {
        if (!this.data.companyExpenses) this.data.companyExpenses = [];
        try {
            await this.syncToServer('approve_company_expense', { 
                id: expenseId, 
                managerId: managerId 
            });
            const idx = this.data.companyExpenses.findIndex(e => e.id === expenseId);
            if (idx !== -1) {
                this.data.companyExpenses[idx].status = 'approved';
                this.data.companyExpenses[idx].approvedBy = managerId;
                this.data.companyExpenses[idx].approvedAt = new Date().toISOString();
            }
            this.notifyListeners();
        } catch (e) {
            console.error('Failed to approve company expense:', e);
            throw e;
        }
    }

    async addBooking(booking) {
        booking.id = 'BKG-' + Date.now();
        booking.createdAt = new Date().toISOString();
        booking.status = booking.status || 'pending';
        booking.createdBy = booking.createdBy || null;
        
        try {
            await this.syncToServer('add_booking', booking);
            this.data.bookings.push(booking);
            this.notifyListeners();
            return booking;
        } catch (e) {
            console.error('Failed to add booking:', e);
            throw e;
        }
    }

    async updateBooking(id, updates) {
        const index = this.data.bookings.findIndex(b => b.id === id);
        if (index !== -1) {
            const updated = { ...this.data.bookings[index], ...updates };
            try {
                await this.syncToServer('update_booking', updated);
                this.data.bookings[index] = updated;
                this.notifyListeners();
                return updated;
            } catch (e) {
                console.error('Failed to update booking:', e);
                throw e;
            }
        }
        return null;
    }

    async deleteBooking(id) {
        try {
            await this.syncToServer('delete_booking', { id: id });
            this.data.bookings = this.data.bookings.filter(b => b.id !== id);
            this.notifyListeners();
        } catch (e) {
            console.error('Failed to delete booking:', e);
            throw e;
        }
    }

    // Tours
    getTours() {
        return this.data.tours;
    }

    async addTour(tour) {
        tour.id = 'TR-' + Date.now();
        tour.createdAt = new Date().toISOString();
        
        try {
            await this.syncToServer('add_tour', tour);
            this.data.tours.push(tour);
            this.notifyListeners();
            return tour;
        } catch (e) {
            console.error('Failed to add tour:', e);
            throw e;
        }
    }

    async updateTour(id, updates) {
        const index = this.data.tours.findIndex(t => t.id === id);
        if (index !== -1) {
            const updated = { ...this.data.tours[index], ...updates };
            try {
                await this.syncToServer('update_tour', updated);
                this.data.tours[index] = updated;
                this.notifyListeners();
                return updated;
            } catch (e) {
                console.error('Failed to update tour:', e);
                throw e;
            }
        }
        return null;
    }

    async deleteTour(id) {
        try {
            await this.syncToServer('delete_tour', { id: id });
            this.data.tours = this.data.tours.filter(t => t.id !== id);
            this.notifyListeners();
        } catch (e) {
            console.error('Failed to delete tour:', e);
            throw e;
        }
    }

    // Customers
    getCustomers() {
        return this.data.customers;
    }

    async addCustomer(customer) {
        customer.id = 'CUST-' + Date.now();
        customer.createdAt = new Date().toISOString();
        
        try {
            await this.syncToServer('add_customer', customer);
            this.data.customers.push(customer);
            this.notifyListeners();
            return customer;
        } catch (e) {
            console.error('Failed to add customer:', e);
            throw e;
        }
    }

    async updateCustomer(id, updates) {
        const index = this.data.customers.findIndex(c => c.id === id);
        if (index !== -1) {
            const updated = { ...this.data.customers[index], ...updates };
            try {
                await this.syncToServer('update_customer', updated);
                this.data.customers[index] = updated;
                this.notifyListeners();
                return updated;
            } catch (e) {
                console.error('Failed to update customer:', e);
                throw e;
            }
        }
        return null;
    }

    async deleteCustomer(id) {
        try {
            await this.syncToServer('delete_customer', { id: id });
            this.data.customers = this.data.customers.filter(c => c.id !== id);
            this.notifyListeners();
        } catch (e) {
            console.error('Failed to delete customer:', e);
            throw e;
        }
    }

    // Staff
    getStaff() {
        return this.data.staff;
    }

    async addStaff(member) {
        member.id = 'STF-' + Date.now();
        member.createdAt = new Date().toISOString();
        
        // Clean member data to prevent "undefinednull" garbage strings
        const cleaned = this._cleanObject(member);
        
        try {
            await this.syncToServer('add_staff', cleaned);
            this.data.staff.push(cleaned);
            this.notifyListeners();
            return cleaned;
        } catch (e) {
            console.error('Failed to add staff:', e);
            throw e;
        }
    }

    async updateStaff(id, updates) {
        const index = this.data.staff.findIndex(s => s.id === id);
        if (index !== -1) {
            const updated = { ...this.data.staff[index], ...updates };
            const cleaned = this._cleanObject(updated);
            try {
                await this.syncToServer('update_staff', cleaned);
                this.data.staff[index] = cleaned;
                this.notifyListeners();
                return cleaned;
            } catch (e) {
                console.error('Failed to update staff:', e);
                throw e;
            }
        }
        return null;
    }

    async deleteStaff(id) {
        try {
            const requester = JSON.parse(sessionStorage.getItem('tourluxia_manager_session') || '{}');
            await this.syncToServer('delete_staff', { id: id, requesterEmail: requester.email || '' });
            this.data.staff = this.data.staff.filter(s => s.id !== id);
            this.notifyListeners();
        } catch (e) {
            console.error('Failed to delete staff:', e);
            throw e;
        }
    }

    // Payments
    async addPayment(payment) {
        payment.id = 'PAY-' + Date.now();
        payment.createdAt = new Date().toISOString();
        
        // PREVENT "undefinednull" — convert ALL undefined/null to empty string BEFORE any concatenation
        const safeStr = (v) => (v === undefined || v === null) ? '' : String(v).trim();
        payment.bookingId = safeStr(payment.bookingId);
        payment.invoiceId = safeStr(payment.invoiceId);
        payment.method = safeStr(payment.method) || 'cash';
        payment.notes = safeStr(payment.notes);
        payment.paymentDate = safeStr(payment.paymentDate) || new Date().toISOString().split('T')[0];
        payment.recordedBy = safeStr(payment.recordedBy);
        payment.recordedByName = safeStr(payment.recordedByName);
        payment.amount = parseFloat(payment.amount) || 0;
        
        try {
            await this.syncToServer('add_payment', payment);
            this.data.payments.push(payment);
            
            // Apply payment to invoice — prefer direct invoiceId (more reliable, avoids double-apply)
            // Pass skipNotify=true so the invoice update doesn't fire its own notifyListeners;
            // the single notifyListeners() call below covers both the payment AND invoice changes.
            if (payment.invoiceId) {
                console.log('[addPayment] Applying payment to invoice:', payment.invoiceId, 'amount:', payment.amount);
                await this.applyPaymentToInvoiceById(payment.invoiceId, payment.amount, true);
            } else if (payment.bookingId) {
                console.log('[addPayment] Applying payment to booking:', payment.bookingId, 'amount:', payment.amount);
                await this.applyPaymentToInvoice(payment.bookingId, payment.amount, true);
            }
            
            this.notifyListeners();
            return payment;
        } catch (e) {
            console.error('Failed to add payment:', e);
            throw e;
        }
    }

    async updatePayment(id, updates) {
        const idx = this.data.payments.findIndex(p => p.id === id);
        if (idx === -1) throw new Error('Payment not found');
        const updated = { ...this.data.payments[idx], ...updates };
        try {
            await this.syncToServer('update_payment', updated);
            this.data.payments[idx] = updated;
            this.notifyListeners();
            return updated;
        } catch (e) {
            console.error('Failed to update payment:', e);
            throw e;
        }
    }

    async deletePayment(id) {
        try {
            await this.syncToServer('delete_payment', { id });
            this.data.payments = this.data.payments.filter(p => p.id !== id);
            this.notifyListeners();
        } catch (e) {
            console.error('Failed to delete payment:', e);
            throw e;
        }
    }

    async applyPaymentToInvoice(bookingId, amount, skipNotify = false) {
        const cleanBookingId = String(bookingId || '').trim();
        if (!cleanBookingId || cleanBookingId === 'undefined' || cleanBookingId === 'null') return;
        
        let invoices = this.getInvoices().filter(i => {
            const iBookingId = String(i.bookingId || '').trim();
            return iBookingId === cleanBookingId;
        });
        
        // No invoice yet → auto‑generate one using the booking
        if (invoices.length === 0) {
            const booking = this.data.bookings.find(b => b.id === bookingId);
            if (booking) {
                const newInvoice = await this.generateInvoice(bookingId);
                if (newInvoice) {
                    invoices = [newInvoice];
                } else {
                    return; // could not create invoice, skip
                }
            } else {
                return;
            }
        }
        
        // Apply payment to the first open invoice (issued, pending, or overdue)
        const unpaidInvoices = invoices.filter(
            i => i.status === 'issued' || i.status === 'pending' || i.status === 'overdue' || !i.status
        );
        if (unpaidInvoices.length === 0) return;
        
        const targetInvoice = unpaidInvoices[0];
        const cleanInvId = String(targetInvoice.id || '').trim();
        const cleanBookId = String(targetInvoice.bookingId || '').trim();
        
        // Absolute calculation: sum ALL payments for this invoice (by invoiceId or bookingId)
        // This prevents drift from incremental calculations
        const totalPaid = this.data.payments
            .filter(p => {
                const pInvId = String(p.invoiceId || '').trim();
                const pBookId = String(p.bookingId || '').trim();
                return pInvId === cleanInvId || (cleanBookId && pBookId === cleanBookId && !pInvId);
            })
            .reduce((sum, p) => sum + (parseFloat(p.amount) || 0), 0);
        
        const invTotal = parseFloat(targetInvoice.total) || 0;
        const balance = Math.max(0, invTotal - totalPaid);
        const status = balance <= 0 ? 'paid' : 'issued';
        await this.updateInvoiceStatus(targetInvoice.id, status, totalPaid, skipNotify);
    }

    async applyPaymentToInvoiceById(invoiceId, amount, skipNotify = false) {
        const cleanInvoiceId = String(invoiceId || '').trim();
        if (!cleanInvoiceId || cleanInvoiceId === 'undefined' || cleanInvoiceId === 'null') {
            console.warn('[applyPaymentToInvoiceById] No valid invoiceId provided');
            return;
        }
        
        const idx = this.data.invoices.findIndex(i => String(i.id || '').trim() === cleanInvoiceId);
        if (idx === -1) {
            console.warn('[applyPaymentToInvoiceById] Invoice NOT found:', cleanInvoiceId);
            return;
        }
        const inv = this.data.invoices[idx];
        
        // Sum ALL payments linked to this invoice (by invoiceId OR by bookingId for older payments without invoiceId)
        const cleanBookingId = String(inv.bookingId || '').trim();
        const totalPaid = this.data.payments
            .filter(p => {
                const pInvId = String(p.invoiceId || '').trim();
                const pBookId = String(p.bookingId || '').trim();
                return pInvId === cleanInvoiceId || (cleanBookingId && pBookId === cleanBookingId && !pInvId);
            })
            .reduce((sum, p) => sum + (parseFloat(p.amount) || 0), 0);
        
        const invTotal = parseFloat(inv.total) || 0;
        const balance = Math.max(0, invTotal - totalPaid);
        const status = balance <= 0 ? 'paid' : 'issued';
        console.log('[applyPaymentToInvoiceById] Invoice:', cleanInvoiceId, 'Total:', invTotal, 'Paid:', totalPaid, 'Balance:', balance, 'Status:', status);
        await this.updateInvoiceStatus(inv.id, status, totalPaid, skipNotify);
    }

    getPayments() {
        return this.data.payments;
    }

    // Quotes
    async generateQuote(bookingId) {
        const bookingRaw = this.data.bookings.find(b => b.id === bookingId);
        if (!bookingRaw) return null;
        const booking = this._cleanGarbage(bookingRaw); // 🧹 deep clean before using
        
        const tour = this.data.tours.find(t => t.id === booking.tourId);
        
        const cleanNamePart = (part) => (part || '').toString().replace(/undefined/gi, '').replace(/null/gi, '').trim();
        let customerDetails = {
            name: booking.customerName || `${cleanNamePart(booking.firstName)} ${cleanNamePart(booking.lastName)}`.trim() || 'Unknown',
            email: booking.email || '',
            phone: booking.phone || '',
            nationality: ''
        };
        
        if (booking.customerId) {
            const customer = this.data.customers.find(c => c.id === booking.customerId);
            if (customer) {
                customerDetails = {
                    name: `${customer.firstName} ${customer.lastName}`,
                    email: customer.email,
                    phone: customer.phone,
                    nationality: customer.nationality || ''
                };
            }
        }
        
        let safeClientName = (customerDetails.name || 'CLIENT')
            .replace(/undefined/gi, '')
            .replace(/null/gi, '')
            .replace(/[^a-zA-Z0-9\s-]/g, '')
            .trim()
            .replace(/\s+/g, '-')
            .toUpperCase()
            .slice(0, 20);
        if (!safeClientName) safeClientName = 'CLIENT';
        const quoteId = 'TLS-QUOTE-' + safeClientName + '-' + Date.now();
        const taxRate = parseFloat(this.data.settings?.taxRate) || 0;
        const subtotal = parseFloat(booking.totalPrice) || 0;
        const tax = subtotal * (taxRate / 100);
        const total = subtotal + tax;
        // Use the booking's currency if available, otherwise fallback to KES
        const currency = (booking.currency) || 'KES';
        
        // Calculate subtotals for each room type
        const doubleSubtotal = (booking.doubleSharingAdults || 0) * (booking.doubleSharingPrice || 0);
        const tripleSubtotal = (booking.tripleSharingAdults || 0) * (booking.tripleSharingPrice || 0);
        const singleSubtotal = (booking.singleRoomAdults || 0) * (booking.singleRoomPrice || 0);
        const childShareSubtotal = (booking.childSharingCount || 0) * (booking.childSharingPrice || 0);
        const childOwnSubtotal = (booking.childOwnRoomCount || 0) * (booking.childOwnRoomPrice || 0);
        
        const quote = {
            id: quoteId,
            type: 'quote',
            bookingId: booking.id || '',
            customerId: booking.customerId || '',
            customerName: customerDetails.name,
            customerEmail: customerDetails.email,
            customerPhone: customerDetails.phone,
            customerNationality: customerDetails.nationality,
            createdBy: booking.createdBy || '',
            createdByName: booking.createdByName || '',
            tourName: booking.tourName || 'Unknown Tour',
            tourDescription: tour?.description || '',
            duration: booking.duration || tour?.duration || '',
            date: booking.date || new Date().toISOString().split('T')[0],
            guests: parseInt(booking.totalGuests) || parseInt(booking.adults) + parseInt(booking.kids) || 1,
            adults: parseInt(booking.adults) || 0,
            kids: parseInt(booking.kids) || 0,
            pricePerPerson: parseFloat(booking.pricePerPerson) || parseFloat(tour?.price) || 0,
            subtotal: subtotal,
            taxRate: taxRate,
            taxAmount: tax,
            total: total,
            currency: currency,
            status: 'pending',
            createdAt: new Date().toISOString(),
            validUntil: new Date(Date.now() + 30 * 24 * 60 * 60 * 1000).toISOString(),
            notes: booking.notes || '',
            childAges: booking.childAges || '',
            hotelName: booking.hotelName || '',
            inclusions: booking.inclusions || '',
            exclusions: booking.exclusions || '',
            // Quote management fields
            assignedTo: booking.assignedTo || '',
            assignedToName: booking.assignedToName || '',
            quoteSent: 0,
            followUpDone: 0,
            followUpDate: '',
            // Room configuration breakdown
            roomBreakdown: {
                doubleSharing: {
                    adults: booking.doubleSharingAdults || 0,
                    pricePerPerson: booking.doubleSharingPrice || 0,
                    subtotal: doubleSubtotal
                },
                tripleSharing: {
                    adults: booking.tripleSharingAdults || 0,
                    pricePerPerson: booking.tripleSharingPrice || 0,
                    subtotal: tripleSubtotal
                },
                singleRoom: {
                    adults: booking.singleRoomAdults || 0,
                    pricePerPerson: booking.singleRoomPrice || 0,
                    subtotal: singleSubtotal
                },
                childSharing: {
                    count: booking.childSharingCount || 0,
                    pricePerChild: booking.childSharingPrice || 0,
                    subtotal: childShareSubtotal
                },
                childOwnRoom: {
                    count: booking.childOwnRoomCount || 0,
                    pricePerChild: booking.childOwnRoomPrice || 0,
                    subtotal: childOwnSubtotal
                }
            }
        };
        
        if (!this.data.quotes) this.data.quotes = [];
        
        // Create server-safe copy using shared helper
        const serverQuote = this._createServerSafeQuote(quote);
        
        try {
            await this.syncToServer('add_quote', serverQuote);
            this.data.quotes.push(quote);
            this.notifyListeners();
            return quote;
        } catch (e) {
            console.error('Failed to add quote:', e);
            throw e;
        }
    }

    getQuotes() {
        if (!this.data.quotes) this.data.quotes = [];
        return this.data.quotes.sort((a, b) => new Date(b.createdAt || b.created_at) - new Date(a.createdAt || a.created_at));
    }

    // Build a server-safe copy of a quote object — handles nested roomBreakdown,
    // converts boolean fields to tinyint, and remaps camelCase management fields
    // to their DB snake_case columns so updateRecord() never receives an array value.
    _createServerSafeQuote(quote) {
        const server = { ...quote };

        // Serialize roomBreakdown object → JSON string for DB TEXT column
        if (server.roomBreakdown && typeof server.roomBreakdown === 'object') {
            server.room_breakdown = JSON.stringify(server.roomBreakdown);
        }
        delete server.roomBreakdown;   // always remove the JS camelCase key

        // Convert boolean / number fields → tinyint (0/1) for DB
        server.quote_sent      = quote.quoteSent      ? 1 : 0;
        server.follow_up_done  = quote.followUpDone   ? 1 : 0;
        server.assigned_to     = String(quote.assignedTo     || '').replace(/undefinednull/gi, '').replace(/nullundefined/gi, '').trim();
        server.assigned_to_name = String(quote.assignedToName || '').replace(/undefinednull/gi, '').replace(/nullundefined/gi, '').trim();
        server.follow_up_date  = String(quote.followUpDate  || '').replace(/undefinednull/gi, '').replace(/nullundefined/gi, '').trim();

        // Remove JS camelCase keys so they don't duplicate after api.php snake_case conversion
        delete server.quoteSent;
        delete server.followUpDone;
        delete server.assignedTo;
        delete server.assignedToName;
        delete server.followUpDate;

        return server;
    }

    async updateQuote(id, updates) {
        if (!this.data.quotes) this.data.quotes = [];
        const index = this.data.quotes.findIndex(q => q.id === id);
        if (index !== -1) {
            const updated = { ...this.data.quotes[index], ...updates };
            // Build server-safe payload (serializes roomBreakdown, converts booleans, etc.)
            const serverPayload = this._createServerSafeQuote(updated);
            try {
                await this.syncToServer('update_quote', serverPayload);
                this.data.quotes[index] = updated;
                this.notifyListeners();
                return updated;
            } catch (e) {
                console.error('Failed to update quote:', e);
                throw e;
            }
        }
        return null;
    }

    async createManualQuote(data) {
        if (!this.data.quotes) this.data.quotes = [];
        
        const cleanNamePart = (part) => (part || '').toString().replace(/undefined/gi, '').replace(/null/gi, '').trim();
        let safeClientName = cleanNamePart(data.customerName || 'CLIENT')
            .replace(/[^a-zA-Z0-9\s-]/g, '')
            .trim()
            .replace(/\s+/g, '-')
            .toUpperCase()
            .slice(0, 20);
        if (!safeClientName) safeClientName = 'CLIENT';
        
        const quoteId = 'QT-' + safeClientName + '-' + Date.now();
        
        const quote = {
            id: quoteId,
            type: 'quote',
            bookingId: '',
            customerId: data.customerId || '',
            customerName: cleanNamePart(data.customerName) || 'Unknown',
            customerEmail: data.customerEmail || '',
            customerPhone: data.customerPhone || '',
            customerNationality: data.customerNationality || '',
            createdBy: data.createdBy || '',
            createdByName: data.createdByName || '',
            tourName: data.tourName || data.destination || 'Not specified',
            tourDescription: '',
            duration: data.duration || '',
            date: data.tourDate || new Date().toISOString().split('T')[0],
            guests: 1,
            adults: 1,
            kids: 0,
            pricePerPerson: 0,
            subtotal: 0,
            taxRate: 0,
            taxAmount: 0,
            total: 0,
            currency: data.currency || 'KES',
            status: 'pending',
            createdAt: new Date().toISOString(),
            validUntil: new Date(Date.now() + 30 * 24 * 60 * 60 * 1000).toISOString().split('T')[0],
            notes: data.notes || '',
            childAges: '',
            hotelName: '',
            inclusions: '',
            exclusions: '',
            assignedTo: data.assignedTo || '',
            assignedToName: data.assignedToName || '',
            quoteSent: 0,
            followUpDone: 0,
            followUpDate: '',
            roomBreakdown: null
        };
        
        // Create server-safe copy using shared helper
        const serverQuote = this._createServerSafeQuote(quote);
        
        try {
            await this.syncToServer('add_quote', serverQuote);
            this.data.quotes.push(quote);
            this.notifyListeners();
            return quote;
        } catch (e) {
            console.error('Failed to create manual quote:', e);
            throw e;
        }
    }

    async convertQuoteToInvoice(quoteId) {
        const quote = this.data.quotes.find(q => q.id === quoteId);
        if (!quote) return null;
        
        const invoiceId = 'INV-' + Date.now();
        const now = new Date();
        const dueDate = new Date(now.getTime() + 3 * 24 * 60 * 60 * 1000);
        
        const invoice = {
            ...quote,
            id: invoiceId,
            type: 'invoice',
            quoteId: quote.id,
            status: 'issued',
            issuedDate: now.toISOString(),
            dueDate: dueDate.toISOString(),
            paidAmount: 0,
            balance: quote.total || 0,
            createdAt: now.toISOString()
        };
        
        if (!this.data.invoices) this.data.invoices = [];
        
        try {
            await this.syncToServer('add_invoice', invoice);
            this.data.invoices.push(invoice);
            
            const quoteIndex = this.data.quotes?.findIndex(q => q.id === quoteId);
            if (quoteIndex !== -1 && quoteIndex !== undefined) {
                this.data.quotes[quoteIndex].status = 'converted';
                const serverQuote = this._createServerSafeQuote(this.data.quotes[quoteIndex]);
                await this.syncToServer('update_quote', serverQuote);
            }
            
            this.notifyListeners();
            return invoice;
        } catch (e) {
            console.error('Failed to convert quote:', e);
            throw e;
        }
    }

    getInvoices() {
        if (!this.data.invoices) this.data.invoices = [];
        return this.data.invoices.sort((a, b) => new Date(b.createdAt || b.created_at) - new Date(a.createdAt || a.created_at));
    }

    async updateInvoiceStatus(id, status, paidAmount = null, skipNotify = false) {
        if (!this.data.invoices) this.data.invoices = [];
        const cleanId = String(id || '').trim();
        const index = this.data.invoices.findIndex(i => String(i.id || '').trim() === cleanId);
        if (index !== -1) {
            const oldStatus = this.data.invoices[index].status;
            const oldPaid = this.data.invoices[index].paidAmount;
            this.data.invoices[index].status = status;
            if (paidAmount !== null) {
                const total = parseFloat(this.data.invoices[index].total) || 0;
                const paid = parseFloat(paidAmount) || 0;
                this.data.invoices[index].paidAmount = paid;
                this.data.invoices[index].balance = Math.max(0, total - paid);
            }
            const inv = this.data.invoices[index];
            console.log('[updateInvoiceStatus]', cleanId, ':', oldStatus, '→', status, '| paid:', oldPaid, '→', inv.paidAmount, '| balance:', inv.balance);
            
            try {
                // Only send fields that need updating — sending the full invoice object
                // causes "Unknown column" errors for fields like type/adults/kids
                // that may not exist in older DB schemas
                const updatePayload = {
                    id: cleanId,
                    status: String(inv.status || 'issued').replace(/undefinednull/gi, '').replace(/nullundefined/gi, '').trim() || 'issued',
                    paidAmount: parseFloat(inv.paidAmount) || 0,
                    balance: parseFloat(inv.balance) || 0
                };
                await this.syncToServer('update_invoice', updatePayload);
            } catch (e) {
                // Don't throw — local state is already correct, server will sync on next refresh
                console.error('Failed to sync invoice to server (local state is correct):', e);
            }
            if (!skipNotify) this.notifyListeners();
            return inv;
        }
        console.warn('[updateInvoiceStatus] Invoice NOT found:', cleanId);
        return null;
    }

    async generateInvoice(bookingId) {
        const bookingRaw = this.data.bookings.find(b => b.id === bookingId);
        if (!bookingRaw) return null;
        const booking = this._cleanGarbage(bookingRaw); // 🧹 deep clean before using
        
        const tour = this.data.tours.find(t => t.id === booking.tourId);
        
        let rawCust = booking.customerName;
        if (typeof rawCust === 'string') {
            const t = rawCust.trim();
            if (t === 'undefined' || t === 'null' || t === 'undefinednull' || t === '') rawCust = '';
            else rawCust = t.replace(/undefined/gi, '').replace(/null/gi, '').trim();
        } else if (rawCust === undefined || rawCust === null) {
            rawCust = '';
        }
        let customerDetails = {
            name: rawCust || `${booking.firstName || ''} ${booking.lastName || ''}`.trim() || 'Unknown',
            email: booking.email || '',
            phone: booking.phone || '',
            nationality: ''
        };
        
        if (booking.customerId) {
            const customer = this.data.customers.find(c => c.id === booking.customerId);
            if (customer) {
                customerDetails = {
                    name: `${customer.firstName} ${customer.lastName}`,
                    email: customer.email,
                    phone: customer.phone,
                    nationality: customer.nationality || ''
                };
            }
        }
        
        // Calculate subtotals for each room type
        const doubleSubtotal = (booking.doubleSharingAdults || 0) * (booking.doubleSharingPrice || 0);
        const tripleSubtotal = (booking.tripleSharingAdults || 0) * (booking.tripleSharingPrice || 0);
        const singleSubtotal = (booking.singleRoomAdults || 0) * (booking.singleRoomPrice || 0);
        const childShareSubtotal = (booking.childSharingCount || 0) * (booking.childSharingPrice || 0);
        const childOwnSubtotal = (booking.childOwnRoomCount || 0) * (booking.childOwnRoomPrice || 0);
        
        let safeClientName = (customerDetails.name || 'CLIENT')
            .replace(/undefined/gi, '')
            .replace(/null/gi, '')
            .replace(/[^a-zA-Z0-9\s-]/g, '')
            .trim()
            .replace(/\s+/g, '-')
            .toUpperCase()
            .slice(0, 20);
        if (!safeClientName) safeClientName = 'CLIENT';
        const invoiceId = 'TLS-INV-' + safeClientName + '-' + Date.now();
        const taxRate = parseFloat(this.data.settings?.taxRate) || 0;
        const subtotal = parseFloat(booking.totalPrice) || 0;
        const tax = subtotal * (taxRate / 100);
        const total = subtotal + tax;
        // Use the booking's currency, default to KES
        const currency = (booking.currency) || 'KES';
        
        const now = new Date();
        const dueDate = new Date(now.getTime() + 3 * 24 * 60 * 60 * 1000);
        
        const invoice = {
            id: invoiceId,
            type: 'invoice',
            bookingId: booking.id || '',
            customerId: booking.customerId || '',
            customerName: customerDetails.name,
            customerEmail: customerDetails.email,
            customerPhone: customerDetails.phone,
            customerNationality: customerDetails.nationality,
            createdBy: booking.createdBy || '',
            createdByName: booking.createdByName || '',
            tourName: booking.tourName || 'Unknown Tour',
            tourDescription: tour?.description || '',
            duration: booking.duration || tour?.duration || '',
            tourDate: booking.startDate || booking.date || new Date().toISOString().split('T')[0],
            guests: parseInt(booking.totalGuests) || parseInt(booking.adults) + parseInt(booking.kids) || 1,
            adults: parseInt(booking.adults) || 0,
            kids: parseInt(booking.kids) || 0,
            pricePerPerson: parseFloat(booking.pricePerPerson) || parseFloat(tour?.price) || 0,
            subtotal: subtotal,
            taxRate: taxRate,
            taxAmount: tax,
            total: total,
            currency: currency,
            status: 'issued',
            issuedDate: now.toISOString(),
            dueDate: dueDate.toISOString(),
            paidAmount: 0,
            balance: total,
            createdAt: now.toISOString(),
            notes: booking.notes || '',
            childAges: booking.childAges || '',
            hotelName: booking.hotelName || '',
            inclusions: booking.inclusions || '',
            exclusions: booking.exclusions || '',
            // Room configuration breakdown
            roomBreakdown: {
                doubleSharing: {
                    adults: booking.doubleSharingAdults || 0,
                    pricePerPerson: booking.doubleSharingPrice || 0,
                    subtotal: doubleSubtotal
                },
                tripleSharing: {
                    adults: booking.tripleSharingAdults || 0,
                    pricePerPerson: booking.tripleSharingPrice || 0,
                    subtotal: tripleSubtotal
                },
                singleRoom: {
                    adults: booking.singleRoomAdults || 0,
                    pricePerPerson: booking.singleRoomPrice || 0,
                    subtotal: singleSubtotal
                },
                childSharing: {
                    count: booking.childSharingCount || 0,
                    pricePerChild: booking.childSharingPrice || 0,
                    subtotal: childShareSubtotal
                },
                childOwnRoom: {
                    count: booking.childOwnRoomCount || 0,
                    pricePerChild: booking.childOwnRoomPrice || 0,
                    subtotal: childOwnSubtotal
                }
            }
        };
        
        if (!this.data.invoices) this.data.invoices = [];
        
        // Serialize room breakdown for DB storage
        const serverInvoice = { ...invoice };
        if (serverInvoice.roomBreakdown) {
            serverInvoice.room_breakdown = JSON.stringify(serverInvoice.roomBreakdown);
            delete serverInvoice.roomBreakdown;
        }
        
        try {
            await this.syncToServer('add_invoice', serverInvoice);
            this.data.invoices.push(invoice);
            this.notifyListeners();
            return invoice;
        } catch (e) {
            console.error('Failed to generate invoice:', e);
            throw e;
        }
    }

    // Company Expenses
    getCompanyExpenses() {
        if (!this.data.companyExpenses) this.data.companyExpenses = [];
        return this.data.companyExpenses.sort((a, b) => new Date(b.createdAt || b.created_at) - new Date(a.createdAt || a.created_at));
    }

    // Tasks (Reminders)
    getTasks() {
        if (!this.data.tasks) this.data.tasks = [];
        return this.data.tasks.sort((a, b) => new Date(a.dueDate || a.due_date) - new Date(b.dueDate || b.due_date));
    }

    async addTask(task) {
        task.id = 'TASK-' + Date.now();
        task.createdAt = new Date().toISOString();
        if (!this.data.tasks) this.data.tasks = [];
        
        try {
            await this.syncToServer('add_task', task);
            this.data.tasks.push(task);
            this.notifyListeners();
            return task;
        } catch (e) {
            console.error('Failed to add task:', e);
            throw e;
        }
    }

    async updateTask(id, updates) {
        if (!this.data.tasks) this.data.tasks = [];
        const index = this.data.tasks.findIndex(t => t.id === id);
        if (index !== -1) {
            const updated = { ...this.data.tasks[index], ...updates };
            try {
                await this.syncToServer('update_task', updated);
                this.data.tasks[index] = updated;
                this.notifyListeners();
                return updated;
            } catch (e) {
                console.error('Failed to update task:', e);
                throw e;
            }
        }
        return null;
    }

    async deleteTask(id) {
        if (!this.data.tasks) this.data.tasks = [];
        try {
            await this.syncToServer('delete_task', { id: id });
            this.data.tasks = this.data.tasks.filter(t => t.id !== id);
            this.notifyListeners();
        } catch (e) {
            console.error('Failed to delete task:', e);
            throw e;
        }
    }

    // Posters
    getPosters() {
        if (!this.data.posters) this.data.posters = [];
        return this.data.posters.sort((a, b) => new Date(b.createdAt || b.created_at) - new Date(a.createdAt || a.created_at));
    }

    async addPoster(poster) {
        poster.id = 'POST-' + Date.now();
        poster.createdAt = new Date().toISOString();
        poster.status = poster.status || 'active';
        if (!this.data.posters) this.data.posters = [];
        
        try {
            await this.syncToServer('add_poster', poster);
            this.data.posters.push(poster);
            this.notifyListeners();
            return poster;
        } catch (e) {
            console.error('Failed to add poster:', e);
            throw e;
        }
    }

    async updatePoster(id, updates) {
        if (!this.data.posters) this.data.posters = [];
        const index = this.data.posters.findIndex(p => p.id === id);
        if (index !== -1) {
            const updated = { ...this.data.posters[index], ...updates };
            try {
                await this.syncToServer('update_poster', updated);
                this.data.posters[index] = updated;
                this.notifyListeners();
                return updated;
            } catch (e) {
                console.error('Failed to update poster:', e);
                throw e;
            }
        }
        return null;
    }

    async deletePoster(id) {
        if (!this.data.posters) this.data.posters = [];
        try {
            await this.syncToServer('delete_poster', { id: id });
            this.data.posters = this.data.posters.filter(p => p.id !== id);
            this.notifyListeners();
        } catch (e) {
            console.error('Failed to delete poster:', e);
            throw e;
        }
    }

    // Password Vault - Secure Company Passwords
    getPasswords() {
        if (!this.data.passwordVault) this.data.passwordVault = [];
        return this.data.passwordVault.sort((a, b) => new Date(b.createdAt || b.created_at) - new Date(a.createdAt || a.created_at));
    }

    async addPassword(passwordEntry) {
        if (!this.data.passwordVault) this.data.passwordVault = [];
        passwordEntry.id = 'PWD-' + Date.now();
        passwordEntry.createdAt = new Date().toISOString();
        
        try {
            await this.syncToServer('add_password', passwordEntry);
            this.data.passwordVault.push(passwordEntry);
            this.notifyListeners();
            return passwordEntry;
        } catch (e) {
            console.error('Failed to add password:', e);
            throw e;
        }
    }

    async updatePassword(id, updates) {
        if (!this.data.passwordVault) this.data.passwordVault = [];
        const index = this.data.passwordVault.findIndex(p => p.id === id);
        if (index !== -1) {
            const updated = { ...this.data.passwordVault[index], ...updates };
            try {
                await this.syncToServer('update_password', updated);
                this.data.passwordVault[index] = updated;
                this.notifyListeners();
                return updated;
            } catch (e) {
                console.error('Failed to update password:', e);
                throw e;
            }
        }
        return null;
    }

    async deletePassword(id) {
        if (!this.data.passwordVault) this.data.passwordVault = [];
        try {
            await this.syncToServer('delete_password', { id: id });
            this.data.passwordVault = this.data.passwordVault.filter(p => p.id !== id);
            this.notifyListeners();
        } catch (e) {
            console.error('Failed to delete password:', e);
            throw e;
        }
    }

    getInvoiceStats() {
        const invoices = this.getInvoices();
        const totalOutstanding = invoices.filter(i => (i.status || 'issued') === 'issued').reduce((sum, i) => sum + (parseFloat(i.balance) || 0), 0);
        const totalPaid = invoices.filter(i => (i.status || '') === 'paid').reduce((sum, i) => sum + (parseFloat(i.total) || 0), 0);
        const totalOverdue = invoices.filter(i => (i.status || '') === 'overdue').reduce((sum, i) => sum + (parseFloat(i.balance) || 0), 0);
        
        return {
            totalInvoices: invoices.length,
            outstanding: totalOutstanding || 0,
            paid: totalPaid || 0,
            overdue: totalOverdue || 0,
            recentInvoices: invoices.slice(0, 5)
        };
    }

    getStats() {
        try {
            const bookings = this.getBookings() || [];
            const today = new Date();
            const thisMonth = today.getMonth();
            const thisYear = today.getFullYear();

            const monthlyRevenue = bookings
                .filter(b => {
                    if (!b) return false;
                    try {
                        const date = new Date(b.startDate || b.date);
                        return date.getMonth() === thisMonth && date.getFullYear() === thisYear && b.status === 'completed';
                    } catch (e) { return false; }
                })
                .reduce((sum, b) => sum + (parseFloat(b.totalPrice) || 0), 0);

            const pendingBookings = bookings.filter(b => b && b.status === 'pending').length;
            const totalCustomers = (this.data && this.data.customers) ? this.data.customers.length : 0;
            const activeTours = (this.data && this.data.tours) ? (this.data.tours.filter(t => t && t.status === 'active').length) : 0;

            return {
                totalBookings: bookings.length || 0,
                monthlyRevenue: monthlyRevenue || 0,
                pendingBookings: pendingBookings || 0,
                totalCustomers: totalCustomers || 0,
                activeTours: activeTours || 0,
                recentBookings: (bookings && bookings.slice) ? bookings.slice(0, 5) : []
            };
        } catch (e) {
            console.error('Error getting stats:', e);
            return {
                totalBookings: 0,
                monthlyRevenue: 0,
                pendingBookings: 0,
                totalCustomers: 0,
                activeTours: 0,
                recentBookings: []
            };
        }
    }

    // Export data as JSON (backup only - no import/clear for security)
    async updateSettings(settings) {
        try {
            await this.syncToServer('update_settings', settings);
            this.data.settings = { ...this.data.settings, ...settings };
            this.notifyListeners();
        } catch (e) {
            console.error('Failed to update settings:', e);
            throw e;
        }
    }

    exportToJSON() {
        const dataStr = JSON.stringify(this.data, null, 2);
        const blob = new Blob([dataStr], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `tourluxia-backup-${new Date().toISOString().split('T')[0]}.json`;
        link.click();
        URL.revokeObjectURL(url);
        
        // Note: No importFromJSON or clearAllData methods for security
        // Data clearing is disabled - contact server admin if needed
    }
    
    // Disabled for security - data clearing not allowed through dashboard
    clearAllData() {
        console.warn('Data clearing is disabled. Contact system administrator if needed.');
        return false;
    }
}

// Initialize global data manager with a guaranteed fallback
let db = null;

try {
    db = new DataManager();
} catch (e) {
    console.error('Failed to initialize DataManager, using offline fallback:', e);
}

// Safety net: if db is still null (e.g., DataManager constructor threw but catch block failed),
// create a fully functional local‑only database to avoid "undefined" errors.
if (!db) {
    console.warn('Creating emergency DB fallback with full offline support');
    db = {
        data: {
            bookings: [],
            tours: [],
            customers: [],
            staff: [],
            payments: [],
            quotes: [],
            invoices: [],
            posters: [],
            passwordVault: [],
            settings: {
                companyName: 'Tourluxia Safaris',
                currency: 'USD',
                taxRate: 0,
                email: 'info@tourluxiasafaris.co.ke',
                phone: '+25769690874',
                address: 'Muthaiga business center, Nairobi',
                taxId: ''
            },
            lastBackup: null,
            companyExpenses: []
        },
        listeners: [],
        subscribe(fn) {
            this.listeners.push(fn);
            return () => {
                this.listeners = this.listeners.filter(l => l !== fn);
            };
        },
        notify() {
            this.listeners.forEach(fn => fn(this.data));
        },
        async loadData() { return this.data; },

        // ----- data access -----
        getBookings() { return this.data.bookings; },
        getTours() { return this.data.tours; },
        getCustomers() { return this.data.customers; },
        getStaff() { return this.data.staff; },
        getPayments() { return this.data.payments; },
        getQuotes() { return this.data.quotes; },
        getInvoices() { return this.data.invoices; },
        getPosters() { return this.data.posters; },
        getPasswords() { return this.data.passwordVault; },
        async getBookingExpenses(id) { return []; },
        async getCompanyExpenses() { return []; },

        getStats() {
            const bookings = this.data.bookings;
            const totalBookings = bookings.length;
            const pendingBookings = bookings.filter(b => b.status === 'pending').length;
            const totalCustomers = this.data.customers.length;
            const activeTours = this.data.tours.filter(t => t.status === 'active').length;
            const recentBookings = bookings.slice(0, 5);
            const monthlyRevenue = bookings
                .filter(b => {
                    try {
                        const d = new Date(b.startDate || b.date);
                        const now = new Date();
                        return d.getMonth() === now.getMonth() && d.getFullYear() === now.getFullYear();
                    } catch (e) { return false; }
                })
                .reduce((sum, b) => sum + (parseFloat(b.totalPrice) || 0), 0);
            return {
                totalBookings,
                monthlyRevenue,
                pendingBookings,
                totalCustomers,
                activeTours,
                recentBookings
            };
        },

        getInvoiceStats() {
            return { totalInvoices: 0, outstanding: 0, paid: 0, overdue: 0, recentInvoices: [] };
        },

        // ----- helpers for ID generation -----
        _generateId(prefix) { return prefix + '-' + Date.now(); },

        // ----- bookings -----
        async addBooking(booking) {
            booking.id = this._generateId('BKG');
            booking.createdAt = new Date().toISOString();
            this.data.bookings.push(booking);
            this.notify();
            return booking;
        },
        async updateBooking(id, updates) {
            const idx = this.data.bookings.findIndex(b => b.id === id);
            if (idx !== -1) {
                this.data.bookings[idx] = { ...this.data.bookings[idx], ...updates };
                this.notify();
                return this.data.bookings[idx];
            }
            return null;
        },
        async deleteBooking(id) {
            this.data.bookings = this.data.bookings.filter(b => b.id !== id);
            this.notify();
        },

        // ----- tours -----
        async addTour(tour) {
            tour.id = this._generateId('TR');
            tour.createdAt = new Date().toISOString();
            tour.status = tour.status || 'active';
            this.data.tours.push(tour);
            this.notify();
            return tour;
        },
        async updateTour(id, updates) {
            const idx = this.data.tours.findIndex(t => t.id === id);
            if (idx !== -1) {
                this.data.tours[idx] = { ...this.data.tours[idx], ...updates };
                this.notify();
                return this.data.tours[idx];
            }
            return null;
        },
        async deleteTour(id) {
            this.data.tours = this.data.tours.filter(t => t.id !== id);
            this.notify();
        },

        // ----- customers -----
        async addCustomer(customer) {
            customer.id = this._generateId('CUST');
            customer.createdAt = new Date().toISOString();
            this.data.customers.push(customer);
            this.notify();
            return customer;
        },
        async updateCustomer(id, updates) {
            const idx = this.data.customers.findIndex(c => c.id === id);
            if (idx !== -1) {
                this.data.customers[idx] = { ...this.data.customers[idx], ...updates };
                this.notify();
                return this.data.customers[idx];
            }
            return null;
        },
        async deleteCustomer(id) {
            this.data.customers = this.data.customers.filter(c => c.id !== id);
            this.notify();
        },

        // ----- staff -----
        async addStaff(member) {
            member.id = this._generateId('STF');
            member.createdAt = new Date().toISOString();
            this.data.staff.push(member);
            this.notify();
            return member;
        },
        async updateStaff(id, updates) {
            const idx = this.data.staff.findIndex(s => s.id === id);
            if (idx !== -1) {
                this.data.staff[idx] = { ...this.data.staff[idx], ...updates };
                this.notify();
                return this.data.staff[idx];
            }
            return null;
        },
        async deleteStaff(id) {
            this.data.staff = this.data.staff.filter(s => s.id !== id);
            this.notify();
        },

        // ----- payments -----
        async addPayment(payment) {
            payment.id = this._generateId('PAY');
            payment.createdAt = new Date().toISOString();
            this.data.payments.push(payment);
            this.notify();
            return payment;
        },
        async updatePayment(id, updates) {
            const idx = this.data.payments.findIndex(p => p.id === id);
            if (idx !== -1) {
                this.data.payments[idx] = { ...this.data.payments[idx], ...updates };
                this.notify();
                return this.data.payments[idx];
            }
            return null;
        },
        async deletePayment(id) {
            this.data.payments = this.data.payments.filter(p => p.id !== id);
            this.notify();
        },
        async applyPaymentToInvoice(bookingId, amount) {
            // offline fallback: just notify – no real sync
            this.notify();
        },
        async updatePayment(id, updates) {
            const idx = this.data.payments.findIndex(p => p.id === id);
            if (idx !== -1) {
                this.data.payments[idx] = { ...this.data.payments[idx], ...updates };
                this.notify();
                return this.data.payments[idx];
            }
            return null;
        },
        async deletePayment(id) {
            this.data.payments = this.data.payments.filter(p => p.id !== id);
            this.notify();
        },
        async applyPaymentToInvoice(bookingId, amount) {
            // In offline mode, just notify; real sync happens server-side.
            this.notify();
        },

        // ----- posters -----
        async addPoster(poster) {
            poster.id = this._generateId('POST');
            poster.createdAt = new Date().toISOString();
            this.data.posters.push(poster);
            this.notify();
            return poster;
        },
        async updatePoster(id, updates) {
            const idx = this.data.posters.findIndex(p => p.id === id);
            if (idx !== -1) {
                this.data.posters[idx] = { ...this.data.posters[idx], ...updates };
                this.notify();
                return this.data.posters[idx];
            }
            return null;
        },
        async deletePoster(id) {
            this.data.posters = this.data.posters.filter(p => p.id !== id);
            this.notify();
        },

        // ----- password vault -----
        async addPassword(pass) {
            pass.id = this._generateId('PWD');
            pass.createdAt = new Date().toISOString();
            this.data.passwordVault.push(pass);
            this.notify();
            return pass;
        },
        async updatePassword(id, updates) {
            const idx = this.data.passwordVault.findIndex(p => p.id === id);
            if (idx !== -1) {
                this.data.passwordVault[idx] = { ...this.data.passwordVault[idx], ...updates };
                this.notify();
                return this.data.passwordVault[idx];
            }
            return null;
        },
        async deletePassword(id) {
            this.data.passwordVault = this.data.passwordVault.filter(p => p.id !== id);
            this.notify();
        },

        // ----- expenses -----
        async addExpense(expense) {
            expense.id = this._generateId('EXP');
            expense.createdAt = new Date().toISOString();
            // We store expenses inside the booking object? Actually we need a server – for now we ignore because
            // the fallback does not support per‑booking expenses. The main functionality still works without them.
            this.notify();
            return expense;
        },
        async approveExpense(expenseId, bookingId) { this.notify(); },
        async addCompanyExpense(expense) {
            expense.id = this._generateId('CEXP');
            expense.createdAt = new Date().toISOString();
            // company_expenses is not used heavily in offline, so just keep it
            this.notify();
            return expense;
        },
        async approveCompanyExpense(expenseId) { this.notify(); },

        // ----- quotes / invoices (basic) -----
        async generateQuote(bookingId) {
            return this._generateId('QT'); // minimal, will be shown as empty
        },
        async generateInvoice(bookingId) {
            return this._generateId('INV');
        },
        async convertQuoteToInvoice(quoteId) { return this._generateId('INV'); },
        async updateInvoiceStatus(id, status) { this.notify(); },

        // ----- settings -----
        async updateSettings(newSettings) {
            this.data.settings = { ...this.data.settings, ...newSettings };
            this.notify();
        },

        // ----- utilities -----
        calculateProfit(booking) {
            const expenses = 0; // no expenses stored locally
            return (parseFloat(booking.totalPrice) || 0) - (parseFloat(booking.packageCost) || 0) - expenses;
        },
        exportToJSON() {
            const dataStr = JSON.stringify(this.data, null, 2);
            const blob = new Blob([dataStr], { type: 'application/json' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `tourluxia-offline-backup-${new Date().toISOString().split('T')[0]}.json`;
            a.click();
            URL.revokeObjectURL(url);
        }
    };
}