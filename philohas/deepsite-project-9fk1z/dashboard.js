class DashboardApp {
    constructor() {
        this.currentPage = 'dashboard';
        this.isLoggedIn = false;
        this.currentManager = null;
        this.userPermissions = [];
        this.otpValue = null;
        this.otpCallback = null;
        this.otpTimeout = null;
        this.inactivityTimer = null;
        this.INACTIVITY_LIMIT = 30 * 60 * 1000; // 30 minutes
        this.analysisMonth = new Date().getMonth();
        this.analysisYear = new Date().getFullYear();
        this.init();
    }

    hasPermission(perm) {
        if (!this.isLoggedIn || !this.currentManager) return false;
        // Master login always has full access
        if (this.currentManager.email === 'info@tourluxiasafaris.co.ke' && this.currentManager.role === 'manager') return true;
        return this.userPermissions.includes(perm);
    }

    updateSidebarPermissions() {
        document.querySelectorAll('.perm-item').forEach(el => {
            const perm = el.getAttribute('data-perm');
            if (perm && !this.hasPermission(perm)) {
                el.style.display = 'none';
            } else {
                el.style.display = '';
            }
        });
    }

    init() {
        try {
            this.checkDarkMode();
            
            if (typeof db === 'undefined' || db === null) {
                console.error('Database not initialized');
                this.showErrorState('Database connection failed. Please refresh.');
                return;
            }
            
            db.subscribe(() => {
                this.updateUI();
            });
            
            this.checkLoginStatus();
        } catch (e) {
            console.error('Initialization error:', e);
            this.showErrorState('Application error: ' + e.message);
        }
    }

    checkLoginStatus() {
        const sessionManager = sessionStorage.getItem('tourluxia_manager_session');
        if (sessionManager) {
            try {
                let manager = JSON.parse(sessionManager);
                // Kill garbage sessions
                const hasGarbage = Object.values(manager).some(val => 
                    typeof val === 'string' && /undefinednull|nullundefined/.test(val)
                );
                if (hasGarbage) {
                    sessionStorage.removeItem('tourluxia_manager_session');
                    this.showLoginModal();
                    return;
                }

                if (manager && manager.email && manager.role) {
                    // Clean any "undefinednull" garbage from stale session data
                    Object.keys(manager).forEach(key => {
                        if (typeof manager[key] === 'string') {
                            let val = manager[key];
                            const lower = val.toLowerCase().trim();
                            if (lower === 'undefined' || lower === 'null' || lower === 'undefinednull' ||
                                lower === 'nullundefined' || lower === 'nan') {
                                manager[key] = '';
                            } else {
                                val = val.replace(/undefinednull/gi, '').replace(/nullundefined/gi, '');
                                manager[key] = val.trim();
                            }
                        } else if (manager[key] === undefined || manager[key] === null) {
                            manager[key] = '';
                        }
                    });
                    if (manager.email) {
                        this.isLoggedIn = true;
                        this.currentManager = manager;
                        this.userPermissions = manager.permissions || [];
                        sessionStorage.setItem('tourluxia_manager_session', JSON.stringify(manager));
                        this.hideLoginModal();
                        this.postLoginInit();
                        return;
                    }
                }
            } catch (e) {
                sessionStorage.removeItem('tourluxia_manager_session');
            }
        }
        this.showLoginModal();
    }

    showLoginModal() {
        const modal = document.getElementById('login-modal');
        if (modal) modal.classList.remove('hidden');
    }

    hideLoginModal() {
        const modal = document.getElementById('login-modal');
        if (modal) modal.classList.add('hidden');
    }

    async handleLogin(e) {
        e.preventDefault();
        const email = document.getElementById('login-email').value.trim();
        const password = document.getElementById('login-password').value;
        
        console.log('Login attempt:', email);
        
        // MASTER LOGIN FIRST — always works even if server is down
        if (email === 'info@tourluxiasafaris.co.ke' && password === 'Tourluxia@2025') {
            const master = {
                id: 'MASTER',
                firstName: 'Manager',
                lastName: '',
                email: 'info@tourluxiasafaris.co.ke',
                role: 'manager',
                permissions: []
            };
            this.currentManager = master;
            this.isLoggedIn = true;
            this.userPermissions = [
                'manage_users','create_user','edit_user','delete_user','change_password',
                'manage_roles','create_role','edit_role','delete_role',
                'manage_bookings','create_booking','edit_booking','delete_booking',
                'manage_payments','create_payment','edit_payment','delete_payment',
                'create_invoice','manage_invoices','edit_invoice',
                'create_quote','manage_quotes','edit_quote',
                'view_reports','view_finances','export_data','view_statistics',
                'manage_staff','create_staff','edit_staff','delete_staff',
                'manage_media','download_media','delete_media',
                'manage_passwords','add_password','edit_password','delete_password',
                'manage_tasks','create_task','edit_task','delete_task',
                'create_posters','manage_posters','delete_posters',
                'access_admin','manage_admin',
                'manage_attendance','manage_leave','manage_payroll','manage_hrm',
                'manage_expenses','manage_customers','view_calendar',
                'manage_ai_assistant','manage_company_passwords'
            ];
            master.permissions = this.userPermissions;
            sessionStorage.setItem('tourluxia_manager_session', JSON.stringify(master));
            this.updateUserInfo(master);
            this.hideLoginModal();
            this.showToast('Master access granted', 'success');
            this.postLoginInit();
            return;
        }
        
        // NOT master — try server-side authentication for staff
        try {
            const response = await fetch('api.php', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    action: 'login',
                    data: { email, password }
                })
            });
            
            if (!response.ok) {
                this.showToast('Server error (' + response.status + '). Try again.', 'error');
                return;
            }
            
            const result = await response.json();
            
            if (result.success && result.user) {
                const staffUser = result.user;
                const manager = {
                    id: staffUser.id || '',
                    firstName: staffUser.firstName || '',
                    lastName: staffUser.lastName || '',
                    email: staffUser.email || '',
                    role: staffUser.role || 'staff',
                    roleId: staffUser.roleId || '',
                    permissions: Array.isArray(staffUser.permissions) ? staffUser.permissions : []
                };
                // Clean any garbage strings from server response
                Object.keys(manager).forEach(key => {
                    if (typeof manager[key] === 'string') {
                        let val = manager[key];
                        const lower = val.toLowerCase().trim();
                        if (lower === 'undefined' || lower === 'null' || lower === 'undefinednull' ||
                            lower === 'nullundefined' || lower === 'nan' || lower === '') {
                            manager[key] = '';
                        } else {
                            val = val.replace(/undefinednull/gi, '').replace(/nullundefined/gi, '');
                            manager[key] = val.trim();
                        }
                    }
                });
                this.currentManager = manager;
                this.isLoggedIn = true;
                this.userPermissions = manager.permissions || [];
                sessionStorage.setItem('tourluxia_manager_session', JSON.stringify(manager));
                this.updateUserInfo(manager);
                this.hideLoginModal();
                this.showToast(`Welcome back, ${manager.firstName || 'User'}`, 'success');
                this.postLoginInit();
                return;
            } else {
                this.showToast(result.error || 'Invalid credentials', 'error');
                return;
            }
        } catch (err) {
            console.error('Login API error:', err);
            this.showToast('Cannot reach server. Check your connection.', 'error');
            return;
        }
        
        this.showToast('Invalid credentials. Access denied.', 'error');
    }

    updateUserInfo(manager) {
        const nameEl = document.getElementById('user-name');
        const roleEl = document.getElementById('user-role');
        const avatarEl = document.getElementById('user-avatar');
        
        let safeFirst = '';
        let safeLast = '';
        let safeRole = '';
        if (manager && typeof manager === 'object') {
            safeFirst = this.safeStr(manager.firstName);
            safeLast = this.safeStr(manager.lastName);
            safeRole = this.safeStr(manager.role);
        }
        
        if (nameEl) {
            const fullName = `${safeFirst} ${safeLast}`.trim();
            nameEl.textContent = fullName || 'Manager';
        }
        if (roleEl) roleEl.textContent = safeRole || 'Manager';
        if (avatarEl) {
            const f = safeFirst.charAt(0);
            const l = safeLast.charAt(0);
            const initials = (`${f}${l}`).toUpperCase() || 'TS';
            avatarEl.textContent = initials;
        }
    }

    logout() {
        if (confirm('Are you sure you want to logout?')) {
            this.isLoggedIn = false;
            this.currentManager = null;
            if (this.inactivityTimer) {
                clearTimeout(this.inactivityTimer);
                this.inactivityTimer = null;
            }
            sessionStorage.removeItem('tourluxia_manager_session');
            this.showLoginModal();
            const form = document.getElementById('login-form');
            if (form) form.reset();
            this.showToast('Logged out successfully');
        }
    }

    postLoginInit() {
        this.startInactivityTimer();
        this.updateSidebarPermissions();
        this.navigate('dashboard');
        if (typeof lucide !== 'undefined') lucide.createIcons();
        setTimeout(() => {
            const bookingIdMatch = document.querySelector('#modal-container [id^="booking-payments-list-"]');
            if (bookingIdMatch) {
                const currentBookingId = bookingIdMatch.id.replace('booking-payments-list-', '');
                this.loadBookingPayments(currentBookingId);
            }
        }, 50);
    }

    startInactivityTimer() {
        this.resetInactivityTimer();
        const events = ['mousedown', 'mousemove', 'keypress', 'scroll', 'touchstart', 'click'];
        events.forEach(evt => {
            document.addEventListener(evt, () => this.resetInactivityTimer(), true);
        });
    }

    resetInactivityTimer() {
        if (this.inactivityTimer) {
            clearTimeout(this.inactivityTimer);
        }
        this.inactivityTimer = setTimeout(() => {
            this.logoutDueToInactivity();
        }, this.INACTIVITY_LIMIT);
    }

    logoutDueToInactivity() {
        this.isLoggedIn = false;
        this.currentManager = null;
        sessionStorage.removeItem('tourluxia_manager_session');
        this.showLoginModal();
        const form = document.getElementById('login-form');
        if (form) form.reset();
        this.showToast('Logged out due to 30 minutes of inactivity', 'warning');
    }

    checkDarkMode() {
        if (localStorage.getItem('darkMode') === 'true' || 
            (!localStorage.getItem('darkMode') && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
            document.documentElement.classList.add('dark');
        }
    }

    toggleDarkMode() {
        document.documentElement.classList.toggle('dark');
        localStorage.setItem('darkMode', document.documentElement.classList.contains('dark'));
    }

    toggleSidebar() {
        const sidebar = document.getElementById('sidebar');
        if (sidebar) {
            sidebar.classList.toggle('hidden');
            sidebar.classList.toggle('fixed');
            sidebar.classList.toggle('inset-0');
            sidebar.classList.toggle('z-40');
        }
    }

    navigate(page) {
        this.currentPage = page;
        this.updateActiveNav();
        this.loadPage(page);
        if (window.innerWidth < 768) {
            const sidebar = document.getElementById('sidebar');
            if (sidebar) sidebar.classList.add('hidden');
        }
    }

    updateActiveNav() {
        document.querySelectorAll('.nav-item').forEach(el => {
            el.classList.remove('bg-safari-800', 'border-l-4', 'border-savanna-500');
        });
        
        const adminPages = ['admin', 'passwords', 'finances'];
        const hrmPages = ['hrm', 'hrm-attendance', 'hrm-leave', 'hrm-payroll'];
        let activePage = this.currentPage;
        if (adminPages.includes(activePage)) activePage = 'admin';
        if (hrmPages.includes(activePage)) activePage = 'hrm';
        
        const activeNav = document.querySelector(`button[onclick*="'${activePage}'"]`);
        if (activeNav) {
            activeNav.classList.add('bg-safari-800', 'border-l-4', 'border-savanna-500');
        }

        const titles = {
            dashboard: 'Dashboard',
            analysis: 'Performance Analysis',
            bookings: 'Booking Management',
            quotes: 'Quotes',
            invoices: 'Invoices',
            posters: 'Marketing Posters',
            customers: 'Customer Database',
            crm: 'CRM',
            calendar: 'Schedule Calendar',
            tasks: 'Reminders',
            staff: 'Staff & Guides',
            settings: 'Settings',
            users: 'User Management',
            hrm: 'HR Management',
            'hrm-attendance': 'Attendance',
            'hrm-leave': 'Leave Management',
            'hrm-payroll': 'Payroll',
            admin: 'Administration',
            passwords: 'Password Vault',
            finances: 'Financial Reports',
            roles: 'Role Management'
        };
        
        const titleEl = document.getElementById('page-title');
        const mobileTitleEl = document.getElementById('page-title-mobile');
        const pageTitle = titles[this.currentPage] || 'Dashboard';
        if (titleEl) titleEl.textContent = pageTitle;
        if (mobileTitleEl) mobileTitleEl.textContent = pageTitle;
    }

    verifyAccessAndNavigate(page, requiredPerm = null) {
        if (!this.isLoggedIn || !this.currentManager) {
            this.showToast('Manager access required. Please login first.', 'error');
            this.showLoginModal();
            return;
        }
        if (requiredPerm && !this.hasPermission(requiredPerm)) {
            this.showToast('You do not have permission to access this section', 'error');
            return;
        }
        this.requestOTP(() => {
            this.currentPage = page;
            this.updateActiveNav();
            this.loadPage(page);
            if (window.innerWidth < 768) {
                const sidebar = document.getElementById('sidebar');
                if (sidebar) sidebar.classList.add('hidden');
            }
        });
    }

    loadPage(page) {
        try {
            const container = document.getElementById('content-area');
            if (!container) return;
            
            const pagePermissions = {
                'bookings': 'manage_bookings',
                'posters': 'manage_posters',
                'quotes': 'manage_quotes',
                'invoices': 'manage_invoices',
                'customers': 'manage_customers',
                'staff': 'manage_staff',
                'hrm': 'manage_hrm',
                'hrm-attendance': 'manage_hrm',
                'hrm-leave': 'manage_hrm',
                'hrm-payroll': 'manage_hrm',
                'admin': 'manage_admin',
                'roles': 'manage_roles',
                'passwords': 'manage_passwords',
                'finances': 'view_finances',
                'analysis': 'view_statistics',
                'calendar': 'view_calendar',
                'ai-assistant': 'manage_ai_assistant',
                'users': 'manage_users',
                'tasks': 'manage_tasks'
            };
            
            if (pagePermissions[page] && !this.hasPermission(pagePermissions[page])) {
                this.showToast('You do not have permission to access this section', 'error');
                return;
            }
            
            container.innerHTML = '';
            
            switch(page) {
                case 'dashboard': this.renderDashboard(container); break;
                case 'analysis': this.renderAnalysis(container); break;
                case 'bookings': this.renderBookings(container); break;
                case 'customers': this.renderCustomers(container); break;
                case 'calendar': this.renderCalendar(container); break;
                case 'staff': this.renderStaff(container); break;
                case 'posters': this.renderPosters(container); break;
                case 'settings': this.renderSettings(container); break;
                case 'admin': this.renderAdminDashboard(container); break;
                case 'quotes': this.renderQuotes(container); break;
                case 'invoices': this.renderInvoices(container); break;
                case 'tasks': this.renderTasks(container); break;
                case 'ai-assistant': this.renderAIAssistant(container); break;
                case 'users': this.renderStaff(container); break;
                case 'hrm': this.renderHRM(container); break;
                case 'hrm-attendance': this.renderHRMAttendance(container); break;
                case 'hrm-leave': this.renderHRMLeave(container); break;
                case 'hrm-payroll': this.renderHRMPayroll(container); break;
                case 'roles': this.renderRolesManagement(container); break;
                default: this.renderDashboard(container);
            }
            
            if (typeof lucide !== 'undefined') lucide.createIcons();
        } catch (e) {
            console.error('Error loading page:', e);
            this.showToast('Error loading page. Please refresh.', 'error');
        }
    }

    // ---------------------------------------------------------------------
    //  RENDER METHODS
    // ---------------------------------------------------------------------
    renderDashboard(container) {
        if (!db || !container) return;
        
        const bookings = this.getVisibleBookings();
        const tours = db.getTours() || [];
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
        
        const stats = {
            totalBookings: bookings.length,
            monthlyRevenue: monthlyRevenue,
            pendingBookings: pendingBookings,
            totalCustomers: db.getCustomers().length,
            activeTours: tours.filter(t => t && t.status === 'active').length,
            recentBookings: bookings.slice(0, 5)
        };

        container.innerHTML = `
            <div class="fade-in space-y-6">
                <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
                    <div class="bg-white dark:bg-gray-800 rounded-xl p-6 shadow-sm border border-gray-100 dark:border-gray-700">
                        <div class="flex items-center justify-between">
                            <div>
                                <p class="text-sm text-gray-500 dark:text-gray-400">Total Bookings</p>
                                <p class="text-2xl font-bold text-gray-800 dark:text-white mt-1">${(stats.totalBookings || 0).toLocaleString()}</p>
                            </div>
                            <div class="w-12 h-12 bg-blue-100 dark:bg-blue-900 rounded-lg flex items-center justify-center">
                                <i data-lucide="calendar-check" class="w-6 h-6 text-blue-600 dark:text-blue-400"></i>
                            </div>
                        </div>
                    </div>
                    
                    <div class="bg-white dark:bg-gray-800 rounded-xl p-6 shadow-sm border border-gray-100 dark:border-gray-700">
                        <div class="flex items-center justify-between">
                            <div>
                                <p class="text-sm text-gray-500 dark:text-gray-400">Total Customers</p>
                                <p class="text-2xl font-bold text-safari-600 dark:text-safari-400 mt-1">${(stats.totalCustomers || 0).toLocaleString()}</p>
                            </div>
                            <div class="w-12 h-12 bg-safari-100 dark:bg-safari-900 rounded-lg flex items-center justify-center">
                                <i data-lucide="users" class="w-6 h-6 text-safari-600 dark:text-safari-400"></i>
                            </div>
                        </div>
                    </div>
                    
                    <div class="bg-white dark:bg-gray-800 rounded-xl p-6 shadow-sm border border-gray-100 dark:border-gray-700">
                        <div class="flex items-center justify-between">
                            <div>
                                <p class="text-sm text-gray-500 dark:text-gray-400">Active Tours</p>
                                <p class="text-2xl font-bold text-green-600 dark:text-green-400 mt-1">${(stats.activeTours || 0).toLocaleString()}</p>
                            </div>
                            <div class="w-12 h-12 bg-green-100 dark:bg-green-900 rounded-lg flex items-center justify-center">
                                <i data-lucide="map" class="w-6 h-6 text-green-600 dark:text-green-400"></i>
                            </div>
                        </div>
                    </div>
                    
                    <div class="bg-white dark:bg-gray-800 rounded-xl p-6 shadow-sm border border-gray-100 dark:border-gray-700">
                        <div class="flex items-center justify-between">
                            <div>
                                <p class="text-sm text-gray-500 dark:text-gray-400">Pending Bookings</p>
                                <p class="text-2xl font-bold text-orange-600 dark:text-orange-400 mt-1">${(stats.pendingBookings || 0).toLocaleString()}</p>
                            </div>
                            <div class="w-12 h-12 bg-orange-100 dark:bg-orange-900 rounded-lg flex items-center justify-center">
                                <i data-lucide="clock" class="w-6 h-6 text-orange-600 dark:text-orange-400"></i>
                            </div>
                        </div>
                    </div>
                </div>

                <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
                    <div class="lg:col-span-3 bg-white dark:bg-gray-800 rounded-xl p-6 shadow-sm border border-gray-100 dark:border-gray-700">
                        <div class="flex justify-between items-center mb-4">
                            <h3 class="text-lg font-semibold text-gray-800 dark:text-white flex items-center gap-2">
                                <i data-lucide="check-square" class="w-5 h-5 text-savanna-500"></i>
                                Pending Reminders
                            </h3>
                            <button onclick="app.navigate('tasks')" class="text-sm text-safari-600 hover:text-safari-700">View All</button>
                        </div>
                        <div id="dashboard-tasks-list" class="space-y-2">
                            Loading reminders...
                        </div>
                    </div>
                </div>

                <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
                    <div class="lg:col-span-2 bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 overflow-hidden">
                        <div class="p-6 border-b border-gray-100 dark:border-gray-700 flex justify-between items-center">
                            <h3 class="text-lg font-semibold text-gray-800 dark:text-white">Recent Bookings</h3>
                            <button onclick="app.navigate('bookings')" class="text-sm text-safari-600 hover:text-safari-800 dark:text-savanna-500">View All</button>
                        </div>
                        <div class="overflow-x-auto">
                            <table class="w-full text-sm text-left">
                                <thead class="bg-gray-50 dark:bg-gray-700 text-gray-500 dark:text-gray-400">
                                    <tr>
                                        <th class="px-6 py-3">ID</th>
                                        <th class="px-6 py-3">Customer</th>
                                        <th class="px-6 py-3">Created By</th>
                                        <th class="px-6 py-3">Status</th>
                                        <th class="px-6 py-3">Amount</th>
                                    </tr>
                                </thead>
                                <tbody class="divide-y divide-gray-100 dark:divide-gray-700">
                                    ${(stats.recentBookings || []).map(b => {
                                        if (!b) return '';
                                        const customerName = this.getCustomerDisplayName(b);
                                        const createdBy = b.createdByName || b.createdBy || 'System';
                                        return `
                                        <tr class="hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">
                                            <td class="px-6 py-4 font-medium text-gray-900 dark:text-white">${b.id || 'N/A'}</td>
                                            <td class="px-6 py-4">${customerName || 'Unknown'}</td>
                                            <td class="px-6 py-4 text-xs text-gray-500">${createdBy || 'System'}</td>
                                            <td class="px-6 py-4">
                                                <span class="px-2 py-1 rounded-full text-xs font-medium ${this.getStatusColor(b.status)}">
                                                    ${b.status || 'pending'}
                                                </span>
                                            </td>
                                            <td class="px-6 py-4 font-medium">${this.formatMoney(b.totalPrice)}</td>
                                        </tr>
                                    `}).join('') || '<tr><td colspan="5" class="px-6 py-4 text-center text-gray-500">No bookings yet</td></tr>'}
                                </tbody>
                            </table>
                        </div>
                    </div>

                    <div class="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 p-6">
                        <h3 class="text-lg font-semibold text-gray-800 dark:text-white mb-4">Quick Actions</h3>
                        <div class="space-y-3">
                            <button onclick="app.showBookingModal()" class="w-full flex items-center gap-3 p-4 rounded-lg border border-gray-200 dark:border-gray-700 hover:border-safari-500 dark:hover:border-savanna-500 hover:bg-safari-50 dark:hover:bg-gray-700 transition-all group">
                                <div class="w-10 h-10 rounded-full bg-blue-100 dark:bg-blue-900 flex items-center justify-center group-hover:scale-110 transition-transform">
                                    <i data-lucide="plus" class="w-5 h-5 text-blue-600 dark:text-blue-400"></i>
                                </div>
                                <div class="text-left">
                                    <p class="font-medium text-gray-800 dark:text-white">New Booking</p>
                                    <p class="text-xs text-gray-500">Create a new reservation</p>
                                </div>
                            </button>
                            
                            <button onclick="app.showPaymentModal()" class="w-full flex items-center gap-3 p-4 rounded-lg border border-gray-200 dark:border-gray-700 hover:border-safari-500 dark:hover:border-savanna-500 hover:bg-safari-50 dark:hover:bg-gray-700 transition-all group">
                                <div class="w-10 h-10 rounded-full bg-green-100 dark:bg-green-900 flex items-center justify-center group-hover:scale-110 transition-transform">
                                    <i data-lucide="credit-card" class="w-5 h-5 text-green-600 dark:text-green-400"></i>
                                </div>
                                <div class="text-left">
                                    <p class="font-medium text-gray-800 dark:text-white">Record Payment</p>
                                    <p class="text-xs text-gray-500">Add customer payment</p>
                                </div>
                            </button>
                            
                            <button onclick="app.showExpenseModal()" class="w-full flex items-center gap-3 p-4 rounded-lg border border-gray-200 dark:border-gray-700 hover:border-safari-500 dark:hover:border-savanna-500 hover:bg-safari-50 dark:hover:bg-gray-700 transition-all group">
                                <div class="w-10 h-10 rounded-full bg-red-100 dark:bg-red-900 flex items-center justify-center group-hover:scale-110 transition-transform">
                                    <i data-lucide="receipt" class="w-5 h-5 text-red-600 dark:text-red-400"></i>
                                </div>
                                <div class="text-left">
                                    <p class="font-medium text-gray-800 dark:text-white">Record Expense</p>
                                    <p class="text-xs text-gray-500">Add company expense</p>
                                </div>
                            </button>
                            
                            <button onclick="app.navigate('customers'); setTimeout(() => app.showCustomerModal(), 100)" class="w-full flex items-center gap-3 p-4 rounded-lg border border-gray-200 dark:border-gray-700 hover:border-safari-500 dark:hover:border-savanna-500 hover:bg-safari-50 dark:hover:bg-gray-700 transition-all group">
                                <div class="w-10 h-10 rounded-full bg-purple-100 dark:bg-purple-900 flex items-center justify-center group-hover:scale-110 transition-transform">
                                    <i data-lucide="user-plus" class="w-5 h-5 text-purple-600 dark:text-purple-400"></i>
                                </div>
                                <div class="text-left">
                                    <p class="font-medium text-gray-800 dark:text-white">Add Customer</p>
                                    <p class="text-xs text-gray-500">Register new customer</p>
                                </div>
                            </button>
                            
                            <button onclick="app.exportData()" class="w-full flex items-center gap-3 p-4 rounded-lg border border-gray-200 dark:border-gray-700 hover:border-safari-500 dark:hover:border-savanna-500 hover:bg-safari-50 dark:hover:bg-gray-700 transition-all group">
                                <div class="w-10 h-10 rounded-full bg-gray-100 dark:bg-gray-900 flex items-center justify-center group-hover:scale-110 transition-transform">
                                    <i data-lucide="download" class="w-5 h-5 text-gray-600 dark:text-gray-400"></i>
                                </div>
                                <div class="text-left">
                                    <p class="font-medium text-gray-800 dark:text-white">Backup Data</p>
                                    <p class="text-xs text-gray-500">Export all data to JSON</p>
                                </div>
                            </button>
                        </div>
                    </div>
                </div>
            </div>
        `;
        setTimeout(() => this.renderDashboardTasks(), 50);
    }

    async renderDashboardTasks() {
        const listEl = document.getElementById('dashboard-tasks-list');
        if (!listEl) return;
        
        const tasks = db.getTasks();
        const pendingTasks = tasks.filter(t => t.status === 'pending');
        
        if (pendingTasks.length === 0) {
            listEl.innerHTML = '<p class="text-sm text-gray-500 italic">No pending reminders. Great job!</p>';
            return;
        }
        
        const today = new Date();
        today.setHours(23,59,59,999);
        
        const items = pendingTasks.slice(0, 5).map(task => {
            const dueDate = new Date(task.dueDate);
            const isOverdue = dueDate < today;
            const booking = task.bookingId ? db.getBookings().find(b => b.id === task.bookingId) : null;
            const bookingLabel = booking ? ` (${booking.id} - ${this.getCustomerDisplayName(booking)})` : '';
            return `
            <div class="flex items-center justify-between p-2 rounded border ${isOverdue ? 'border-red-200 bg-red-50 dark:border-red-800 dark:bg-red-900/20' : 'border-gray-200 dark:border-gray-700'}">
                <div class="flex items-center gap-3 min-w-0">
                    <i data-lucide="${isOverdue ? 'alert-circle' : 'clock'}" class="w-4 h-4 ${isOverdue ? 'text-red-600' : 'text-yellow-600'} shrink-0"></i>
                    <div class="truncate">
                        <p class="text-sm font-medium text-gray-800 dark:text-white truncate">${this.safeStr(task.title)}</p>
                        <p class="text-xs text-gray-500">
                            Due: ${dueDate.toLocaleDateString()} ${isOverdue ? '<span class="text-red-600">(Overdue)</span>' : ''}
                            ${task.description ? ' – ' + this.safeStr(task.description) : ''}
                            ${bookingLabel}
                        </p>
                    </div>
                </div>
                <button onclick="app.completeTask('${task.id}')" class="p-1 hover:bg-green-100 dark:hover:bg-green-900 rounded text-green-600" title="Mark done">
                    <i data-lucide="check" class="w-4 h-4"></i>
                </button>
            </div>
            `;
        }).join('');
        
        listEl.innerHTML = items;
        if (typeof lucide !== 'undefined') lucide.createIcons();
    }

    async completeTask(taskId) {
        try {
            await db.updateTask(taskId, { status: 'completed' });
            this.showToast('Task marked as completed');
            this.renderDashboardTasks();
        } catch (e) {
            this.showToast('Error completing task', 'error');
        }
    }

    getStatusColor(status) {
        const colors = {
            pending: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900 dark:text-yellow-300',
            confirmed: 'bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-300',
            completed: 'bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-300',
            cancelled: 'bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-300'
        };
        return colors[status || 'pending'] || colors.pending;
    }

    isManager() {
        return this.currentManager && (this.currentManager.role === 'manager' || this.currentManager.role === 'admin');
    }

    canCreateQuotes() {
        if (!this.currentManager) return false;
        const role = (this.currentManager.role || '').toLowerCase().trim();
        return role === 'manager' || role === 'admin' || role.includes('social media');
    }

    getVisibleBookings() {
        const all = db.getBookings() || [];
        if (this.isManager()) return all;
        if (!this.currentManager) return [];
        
        const userEmail = this.currentManager.email || '';
        const userName = `${this.currentManager.firstName || ''} ${this.currentManager.lastName || ''}`.trim();
        const firstName = this.currentManager.firstName || '';
        
        return all.filter(b => {
            const createdBy = b.createdBy || '';
            const createdByName = b.createdByName || '';
            return createdBy === userEmail || 
                   createdByName === userName ||
                   createdByName.includes(firstName) ||
                   createdBy.includes(userEmail);
        });
    }

    getVisibleQuotes() {
        const all = db.getQuotes() || [];
        if (this.isManager()) return all;
        if (!this.currentManager) return [];
        
        const userId = String(this.currentManager.id || '').trim();
        const userEmail = String(this.currentManager.email || '').trim();
        const firstName = String(this.currentManager.firstName || '').trim();
        const lastName = String(this.currentManager.lastName || '').trim();
        const userName = `${firstName} ${lastName}`.trim();
        
        return all.filter(q => {
            const assignedTo = String(q.assignedTo || '').trim();
            const assignedToName = String(q.assignedToName || '').trim();
            const createdBy = String(q.createdBy || '').trim();
            
            if (assignedTo && (assignedTo === userId || assignedTo === userEmail)) return true;
            if (assignedToName && (assignedToName === userName || (firstName && assignedToName.includes(firstName)))) return true;
            if (createdBy && (createdBy === userId || createdBy === userEmail)) return true;
            
            return false;
        });
    }

    cleanString(val) {
        if (val === undefined || val === null) return '';
        let str = String(val).trim();
        if (str === '') return '';
        const lower = str.toLowerCase();
        if (lower === 'undefined' || lower === 'null' || lower === 'undefinednull' ||
            lower === 'nullundefined' || lower === 'nan') return '';
        str = str.replace(/undefinednull/gi, '').replace(/nullundefined/gi, '');
        return str.trim();
    }

    safeStr(value) {
        if (value === undefined || value === null) return '';
        if (typeof value === 'number') return isNaN(value) ? '' : String(value);
        if (typeof value !== 'string') return '';
        let str = value.trim();
        if (str === '') return '';
        const lower = str.toLowerCase();
        if (lower === 'undefined' || lower === 'null' || lower === 'undefinednull' ||
            lower === 'nullundefined' || lower === 'nan') return '';
        str = str.replace(/undefinednull/gi, '').replace(/nullundefined/gi, '');
        return str.trim();
    }

    safeNum(value) {
        if (value === undefined || value === null) return 0;
        if (typeof value === 'number') return isNaN(value) ? 0 : value;
        let str = String(value).trim();
        if (str === 'undefined' || str === 'null' || str === 'undefinednull' || str === '') return 0;
        str = str.replace(/undefinednull/gi, '').replace(/nullundefined/gi, '').trim();
        const num = parseFloat(str);
        return isNaN(num) ? 0 : num;
    }

    formatMoney(value) {
        const num = this.safeNum(value);
        return `Kshs ${num.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2})}`;
    }

    getRoomBreakdown(doc) {
        if (doc.roomBreakdown && doc.roomBreakdown.doubleSharing) {
            return doc.roomBreakdown;
        }
        if (doc.bookingId) {
            const booking = db.getBookings().find(b => b.id === doc.bookingId);
            if (booking) {
                return {
                    doubleSharing: {
                        adults: booking.doubleSharingAdults || 0,
                        pricePerPerson: booking.doubleSharingPrice || 0,
                        subtotal: (booking.doubleSharingAdults || 0) * (booking.doubleSharingPrice || 0)
                    },
                    tripleSharing: {
                        adults: booking.tripleSharingAdults || 0,
                        pricePerPerson: booking.tripleSharingPrice || 0,
                        subtotal: (booking.tripleSharingAdults || 0) * (booking.tripleSharingPrice || 0)
                    },
                    singleRoom: {
                        adults: booking.singleRoomAdults || 0,
                        pricePerPerson: booking.singleRoomPrice || 0,
                        subtotal: (booking.singleRoomAdults || 0) * (booking.singleRoomPrice || 0)
                    },
                    childSharing: {
                        count: booking.childSharingCount || 0,
                        pricePerChild: booking.childSharingPrice || 0,
                        subtotal: (booking.childSharingCount || 0) * (booking.childSharingPrice || 0)
                    },
                    childOwnRoom: {
                        count: booking.childOwnRoomCount || 0,
                        pricePerChild: booking.childOwnRoomPrice || 0,
                        subtotal: (booking.childOwnRoomCount || 0) * (booking.childOwnRoomPrice || 0)
                    }
                };
            }
        }
        return null;
    }

    getCustomerDisplayName(booking) {
        if (!booking) return 'Unknown';
        const name = this.safeStr(booking.customerName);
        if (name) return name;
        const first = this.safeStr(booking.firstName);
        const last = this.safeStr(booking.lastName);
        const joined = `${first} ${last}`.trim();
        return joined || 'Unknown';
    }

    showToast(message, type = 'success') {
        const container = document.getElementById('toast-container');
        if (!container) return;
        
        let safeMessage = message || 'An error occurred';
        if (typeof safeMessage !== 'string') safeMessage = JSON.stringify(safeMessage);
        safeMessage = safeMessage.replace(/</g, '&lt;').replace(/>/g, '&gt;');
        
        const toast = document.createElement('div');
        toast.className = `flex items-center gap-2 px-4 py-3 rounded-lg shadow-lg text-white ${type === 'error' ? 'bg-red-600' : 'bg-safari-600'} fade-in`;
        toast.innerHTML = `
            <i data-lucide="${type === 'error' ? 'alert-circle' : 'check-circle'}" class="w-5 h-5"></i>
            <span>${safeMessage}</span>
        `;
        container.appendChild(toast);
        if (typeof lucide !== 'undefined') lucide.createIcons();
        
        setTimeout(() => {
            toast.style.opacity = '0';
            setTimeout(() => toast.remove(), 300);
        }, 3000);
    }

    showErrorState(message) {
        const container = document.getElementById('content-area');
        if (container) {
            container.innerHTML = `
                <div class="flex flex-col items-center justify-center h-full space-y-4 p-8 text-center">
                    <div class="w-16 h-16 bg-red-100 dark:bg-red-900 rounded-full flex items-center justify-center">
                        <i data-lucide="alert-circle" class="w-8 h-8 text-red-600 dark:text-red-400"></i>
                    </div>
                    <h2 class="text-xl font-bold text-gray-800 dark:text-white">Application Error</h2>
                    <p class="text-gray-600 dark:text-gray-400 max-w-md">${message}</p>
                    <button onclick="location.reload()" 
                        class="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg font-medium transition-colors">
                        Reload Page
                    </button>
                </div>
            `;
            if (typeof lucide !== 'undefined') lucide.createIcons();
        }
    }

    updateUI() {
        try {
            const pending = this.getVisibleBookings().filter(b => b.status === 'pending').length;
            const badge = document.getElementById('badge-bookings');
            if (badge) {
                badge.textContent = pending;
                badge.classList.toggle('hidden', pending === 0);
            }
            
            const notifBadge = document.getElementById('notification-badge');
            if (notifBadge) {
                const tasks = (db.getTasks() || []).filter(t => t.status === 'pending');
                const overdueTasks = tasks.filter(t => {
                    if (!t.dueDate) return false;
                    return new Date(t.dueDate) < new Date();
                });
                const hasNotifications = pending > 0 || overdueTasks.length > 0;
                notifBadge.classList.toggle('hidden', !hasNotifications);
            }
        } catch (e) {
            console.error('UI update error:', e);
        }
    }

    // ---------------------------------------------------------------------
    //  BOOKINGS
    // ---------------------------------------------------------------------
    renderBookings(container) {
        const bookings = this.getVisibleBookings();
        container.innerHTML = `
            <div class="fade-in space-y-4">
                <div class="flex justify-between items-center">
                    <h2 class="text-2xl font-bold text-gray-800 dark:text-white">Bookings</h2>
                    <button onclick="app.showBookingModal()" class="px-4 py-2 bg-safari-600 text-white rounded-lg flex items-center gap-2">
                        <i data-lucide="plus" class="w-5 h-5"></i> New Booking
                    </button>
                </div>
                <div class="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 overflow-hidden">
                    <div class="overflow-x-auto">
                        <table class="w-full text-sm text-left">
                            <thead class="bg-gray-50 dark:bg-gray-700 text-gray-500 dark:text-gray-400">
                                <tr>
                                    <th class="px-6 py-3">ID</th>
                                    <th class="px-6 py-3">Customer</th>
                                    <th class="px-6 py-3">Tour</th>
                                    <th class="px-6 py-3">Date</th>
                                    <th class="px-6 py-3">Guests</th>
                                    <th class="px-6 py-3">Total</th>
                                    <th class="px-6 py-3">Status</th>
                                    <th class="px-6 py-3">Actions</th>
                                </tr>
                            </thead>
                            <tbody class="divide-y divide-gray-100 dark:divide-gray-700">
                                ${bookings.length === 0 ? '<tr><td colspan="8" class="px-6 py-4 text-center text-gray-500">No bookings</td></tr>' : bookings.map(b => `
                                    <tr class="hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">
                                        <td class="px-6 py-4 font-medium">${b.id || 'N/A'}</td>
                                        <td class="px-6 py-4">${this.getCustomerDisplayName(b)}</td>
                                        <td class="px-6 py-4">${b.tourName || 'N/A'}</td>
                                        <td class="px-6 py-4">${b.startDate || b.date || ''}</td>
                                        <td class="px-6 py-4">${b.totalGuests || (b.adults + b.kids) || 1}</td>
                                        <td class="px-6 py-4 font-medium">${this.formatMoney(b.totalPrice)}</td>
                                        <td class="px-6 py-4"><span class="px-2 py-1 rounded-full text-xs font-medium ${this.getStatusColor(b.status)}">${b.status || 'pending'}</span></td>
                                        <td class="px-6 py-4">
                                            <div class="flex gap-2">
                                                <button onclick="app.showBookingModal('${b.id}')" class="p-1 hover:text-blue-600" title="Edit"><i data-lucide="edit" class="w-4 h-4"></i></button>
                                                <button onclick="app.generateInvoiceForBooking('${b.id}')" class="p-1 hover:text-green-600" title="Generate Invoice"><i data-lucide="file-plus" class="w-4 h-4"></i></button>
                                                <button onclick="app.generateQuoteForBooking('${b.id}')" class="p-1 hover:text-purple-600" title="Generate Quote"><i data-lucide="file-text" class="w-4 h-4"></i></button>
                                                <button onclick="app.deleteBooking('${b.id}')" class="p-1 hover:text-red-600" title="Delete"><i data-lucide="trash-2" class="w-4 h-4"></i></button>
                                            </div>
                                        </td>
                                    </tr>
                                `).join('')}
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
        `;
    }

    showBookingModal(bookingId = null) {
        const booking = bookingId ? db.getBookings().find(b => b.id === bookingId) : null;
        const modal = document.getElementById('modal-container');
        modal.classList.remove('hidden');
        modal.innerHTML = `
            <div class="bg-white dark:bg-gray-800 rounded-xl shadow-2xl max-w-lg w-full m-4 max-h-[90vh] overflow-y-auto">
                <div class="p-6 border-b border-gray-100 dark:border-gray-700 flex justify-between items-center">
                    <h3 class="text-xl font-bold">${booking ? 'Edit' : 'New'} Booking</h3>
                    <button onclick="app.closeModal()" class="p-2 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg"><i data-lucide="x" class="w-6 h-6"></i></button>
                </div>
                <form onsubmit="app.saveBooking(event, '${bookingId || ''}')" class="p-6 space-y-4">
                    <div class="grid grid-cols-2 gap-4">
                        <div>
                            <label class="block text-sm font-medium mb-1">First Name</label>
                            <input type="text" name="firstName" value="${booking?.firstName || ''}" required class="w-full px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-800 dark:text-white">
                        </div>
                        <div>
                            <label class="block text-sm font-medium mb-1">Last Name</label>
                            <input type="text" name="lastName" value="${booking?.lastName || ''}" required class="w-full px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-800 dark:text-white">
                        </div>
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Email</label>
                        <input type="email" name="email" value="${booking?.email || ''}" class="w-full px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-800 dark:text-white">
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Phone</label>
                        <input type="text" name="phone" value="${booking?.phone || ''}" class="w-full px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-800 dark:text-white">
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Tour Name</label>
                        <input type="text" name="tourName" value="${booking?.tourName || ''}" required class="w-full px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-800 dark:text-white">
                    </div>
                    <div class="grid grid-cols-2 gap-4">
                        <div>
                            <label class="block text-sm font-medium mb-1">Start Date</label>
                            <input type="date" name="startDate" value="${booking?.startDate || ''}" required class="w-full px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-800 dark:text-white">
                        </div>
                        <div>
                            <label class="block text-sm font-medium mb-1">End Date</label>
                            <input type="date" name="endDate" value="${booking?.endDate || ''}" class="w-full px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-800 dark:text-white">
                        </div>
                    </div>
                    <div class="grid grid-cols-2 gap-4">
                        <div>
                            <label class="block text-sm font-medium mb-1">Adults</label>
                            <input type="number" name="adults" value="${booking?.adults || 1}" min="1" class="w-full px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-800 dark:text-white">
                        </div>
                        <div>
                            <label class="block text-sm font-medium mb-1">Kids</label>
                            <input type="number" name="kids" value="${booking?.kids || 0}" min="0" class="w-full px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-800 dark:text-white">
                        </div>
                    </div>
                    <div class="grid grid-cols-2 gap-4">
                        <div>
                            <label class="block text-sm font-medium mb-1">Total Price</label>
                            <input type="number" step="0.01" name="totalPrice" value="${booking?.totalPrice || ''}" class="w-full px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-800 dark:text-white">
                        </div>
                        <div>
                            <label class="block text-sm font-medium mb-1">Package Cost</label>
                            <input type="number" step="0.01" name="packageCost" value="${booking?.packageCost || ''}" class="w-full px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-800 dark:text-white">
                        </div>
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Status</label>
                        <select name="status" class="w-full px-3 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-800 dark:text-white">
                            <option value="pending" ${booking?.status === 'pending' ? 'selected' : ''}>Pending</option>
                            <option value="confirmed" ${booking?.status === 'confirmed' ? 'selected' : ''}>Confirmed</option>
                            <option value="completed" ${booking?.status === 'completed' ? 'selected' : ''}>Completed</option>
                            <option value="cancelled" ${booking?.status === 'cancelled' ? 'selected' : ''}>Cancelled</option>
                        </select>
                    </div>
                    <div class="flex gap-3 pt-4">
                        <button type="button" onclick="app.closeModal()" class="flex-1 px-4 py-2 border border-gray-200 dark:border-gray-700 rounded-lg">Cancel</button>
                        <button type="submit" class="flex-1 px-4 py-2 bg-safari-600 hover:bg-safari-700 text-white rounded-lg font-medium">Save Booking</button>
                    </div>
                </form>
            </div>
        `;
        if (typeof lucide !== 'undefined') lucide.createIcons();
    }

    async saveBooking(e, bookingId) {
        e.preventDefault();
        const formData = new FormData(e.target);
        const data = Object.fromEntries(formData.entries());
        
        // Clean data
        Object.keys(data).forEach(key => {
            data[key] = this.safeStr(data[key]);
        });
        data.totalPrice = this.safeNum(data.totalPrice);
        data.packageCost = this.safeNum(data.packageCost);
        data.adults = parseInt(data.adults) || 1;
        data.kids = parseInt(data.kids) || 0;
        data.totalGuests = data.adults + data.kids;
        data.createdBy = this.currentManager?.email || '';
        data.createdByName = `${this.currentManager?.firstName || ''} ${this.currentManager?.lastName || ''}`.trim();
        
        try {
            if (bookingId) {
                await db.updateBooking(bookingId, data);
                this.showToast('Booking updated');
            } else {
                await db.addBooking(data);
                this.showToast('Booking created');
            }
            this.closeModal();
            this.renderBookings(document.getElementById('content-area'));
        } catch (err) {
            this.showToast('Error saving booking', 'error');
        }
    }

    async deleteBooking(id) {
        if (!this.hasPermission('delete_booking')) {
            this.showToast('You do not have permission to delete bookings', 'error');
            return;
        }
        if (confirm('Are you sure you want to delete this booking?')) {
            try {
                await db.deleteBooking(id);
                this.showToast('Booking deleted');
                this.renderBookings(document.getElementById('content-area'));
            } catch (e) {
                this.showToast('Error deleting booking', 'error');
            }
        }
    }

    async generateInvoiceForBooking(bookingId) {
        if (!this.hasPermission('create_invoice')) {
            this.showToast('You do not have permission to create invoices', 'error');
            return;
        }
        try {
            const invoice = await db.generateInvoice(bookingId);
            this.showToast('Invoice generated: ' + invoice.id);
            this.renderBookings(document.getElementById('content-area'));
        } catch (err) {
            this.showToast('Error generating invoice', 'error');
        }
    }

    async generateQuoteForBooking(bookingId) {
        if (!this.hasPermission('create_quote')) {
            this.showToast('You do not have permission to create quotes', 'error');
            return;
        }
        try {
            const quote = await db.generateQuote(bookingId);
            this.showToast('Quote generated: ' + quote.id);
        } catch (err) {
            this.showToast('Error generating quote', 'error');
        }
    }

    // ---------------------------------------------------------------------
    //  CUSTOMERS
    // ---------------------------------------------------------------------
    renderCustomers(container) {
        const customers = db.getCustomers();
        container.innerHTML = `
            <div class="fade-in space-y-4">
                <div class="flex justify-between items-center">
                    <h2 class="text-2xl font-bold">Customers</h2>
                    <button onclick="app.showCustomerModal()" class="px-4 py-2 bg-safari-600 text-white rounded-lg flex items-center gap-2">
                        <i data-lucide="plus" class="w-5 h-5"></i> Add Customer
                    </button>
                </div>
                <div class="bg-white dark:bg-gray-800 rounded-xl shadow-sm overflow-hidden">
                    <table class="w-full text-sm text-left">
                        <thead class="bg-gray-50 dark:bg-gray-700">
                            <tr>
                                <th class="px-6 py-3">Name</th>
                                <th class="px-6 py-3">Email</th>
                                <th class="px-6 py-3">Phone</th>
                                <th class="px-6 py-3">Nationality</th>
                                <th class="px-6 py-3">Actions</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-gray-100 dark:divide-gray-700">
                            ${customers.length === 0 ? '<tr><td colspan="5" class="px-6 py-4 text-center">No customers</td></tr>' : customers.map(c => `
                                <tr class="hover:bg-gray-50 dark:hover:bg-gray-700">
                                    <td class="px-6 py-4">${c.firstName} ${c.lastName}</td>
                                    <td class="px-6 py-4">${c.email || '-'}</td>
                                    <td class="px-6 py-4">${c.phone || '-'}</td>
                                    <td class="px-6 py-4">${c.nationality || '-'}</td>
                                    <td class="px-6 py-4">
                                        <button onclick="app.showCustomerModal('${c.id}')" class="p-1 hover:text-blue-600"><i data-lucide="edit" class="w-4 h-4"></i></button>
                                        <button onclick="app.deleteCustomer('${c.id}')" class="p-1 hover:text-red-600"><i data-lucide="trash-2" class="w-4 h-4"></i></button>
                                    </td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>
            </div>
        `;
    }

    showCustomerModal(customerId = null) {
        const customer = customerId ? db.getCustomers().find(c => c.id === customerId) : null;
        const modal = document.getElementById('modal-container');
        modal.classList.remove('hidden');
        modal.innerHTML = `
            <div class="bg-white dark:bg-gray-800 rounded-xl shadow-2xl max-w-md w-full m-4">
                <div class="p-6 border-b flex justify-between">
                    <h3 class="text-xl font-bold">${customer ? 'Edit' : 'Add'} Customer</h3>
                    <button onclick="app.closeModal()" class="p-2 hover:bg-gray-100 rounded-lg"><i data-lucide="x" class="w-6 h-6"></i></button>
                </div>
                <form onsubmit="app.saveCustomer(event, '${customerId || ''}')" class="p-6 space-y-4">
                    <div class="grid grid-cols-2 gap-4">
                        <div>
                            <label class="block text-sm font-medium mb-1">First Name</label>
                            <input type="text" name="firstName" value="${customer?.firstName || ''}" required class="w-full px-3 py-2 rounded-lg border ...">
                        </div>
                        <div>
                            <label class="block text-sm font-medium mb-1">Last Name</label>
                            <input type="text" name="lastName" value="${customer?.lastName || ''}" required class="w-full px-3 py-2 rounded-lg border ...">
                        </div>
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Email</label>
                        <input type="email" name="email" value="${customer?.email || ''}" class="w-full px-3 py-2 rounded-lg border ...">
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Phone</label>
                        <input type="text" name="phone" value="${customer?.phone || ''}" class="w-full px-3 py-2 rounded-lg border ...">
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Nationality</label>
                        <input type="text" name="nationality" value="${customer?.nationality || ''}" class="w-full px-3 py-2 rounded-lg border ...">
                    </div>
                    <div class="flex gap-3 pt-4">
                        <button type="button" onclick="app.closeModal()" class="flex-1 px-4 py-2 border rounded-lg">Cancel</button>
                        <button type="submit" class="flex-1 px-4 py-2 bg-safari-600 text-white rounded-lg font-medium">Save</button>
                    </div>
                </form>
            </div>
        `;
        if (typeof lucide !== 'undefined') lucide.createIcons();
    }

    async saveCustomer(e, customerId) {
        e.preventDefault();
        const formData = new FormData(e.target);
        const data = Object.fromEntries(formData.entries());
        try {
            if (customerId) {
                await db.updateCustomer(customerId, data);
                this.showToast('Customer updated');
            } else {
                await db.addCustomer(data);
                this.showToast('Customer added');
            }
            this.closeModal();
            this.renderCustomers(document.getElementById('content-area'));
        } catch (err) {
            this.showToast('Error saving customer', 'error');
        }
    }

    async deleteCustomer(id) {
        if (confirm('Delete this customer?')) {
            await db.deleteCustomer(id);
            this.renderCustomers(document.getElementById('content-area'));
        }
    }

    // ---------------------------------------------------------------------
    //  STAFF / USERS
    // ---------------------------------------------------------------------
    renderStaff(container) {
        const staff = db.getStaff();
        const roles = db.getRoles();
        container.innerHTML = `
            <div class="fade-in space-y-4">
                <div class="flex justify-between items-center">
                    <h2 class="text-2xl font-bold">Staff & Users</h2>
                    <button onclick="app.showStaffModal()" class="px-4 py-2 bg-safari-600 text-white rounded-lg flex items-center gap-2">
                        <i data-lucide="plus" class="w-5 h-5"></i> Add Staff
                    </button>
                </div>
                <div class="bg-white dark:bg-gray-800 rounded-xl shadow-sm overflow-hidden">
                    <table class="w-full text-sm text-left">
                        <thead class="bg-gray-50 dark:bg-gray-700">
                            <tr>
                                <th class="px-6 py-3">Name</th>
                                <th class="px-6 py-3">Role</th>
                                <th class="px-6 py-3">Email</th>
                                <th class="px-6 py-3">Phone</th>
                                <th class="px-6 py-3">Actions</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y">
                            ${staff.map(s => `
                                <tr>
                                    <td class="px-6 py-4">${s.firstName} ${s.lastName}</td>
                                    <td class="px-6 py-4">${s.role || 'Staff'}</td>
                                    <td class="px-6 py-4">${s.email || '-'}</td>
                                    <td class="px-6 py-4">${s.phone || '-'}</td>
                                    <td class="px-6 py-4">
                                        <button onclick="app.showStaffModal('${s.id}')" class="p-1 hover:text-blue-600"><i data-lucide="edit" class="w-4 h-4"></i></button>
                                        <button onclick="app.deleteStaff('${s.id}')" class="p-1 hover:text-red-600"><i data-lucide="trash-2" class="w-4 h-4"></i></button>
                                    </td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>
            </div>
        `;
    }

    showStaffModal(staffId = null) {
        const staffData = staffId ? db.getStaff().find(s => s.id === staffId) : null;
        const roles = db.getRoles();
        const modal = document.getElementById('modal-container');
        modal.classList.remove('hidden');
        modal.innerHTML = `
            <div class="bg-white dark:bg-gray-800 rounded-xl shadow-2xl max-w-lg w-full m-4">
                <div class="p-6 border-b flex justify-between">
                    <h3 class="text-xl font-bold">${staffData ? 'Edit' : 'Add'} Staff</h3>
                    <button onclick="app.closeModal()" class="p-2 hover:bg-gray-100 rounded-lg"><i data-lucide="x" class="w-6 h-6"></i></button>
                </div>
                <form onsubmit="app.saveStaff(event, '${staffId || ''}')" class="p-6 space-y-4">
                    <div class="grid grid-cols-2 gap-4">
                        <div>
                            <label class="block text-sm font-medium mb-1">First Name</label>
                            <input type="text" name="firstName" value="${staffData?.firstName || ''}" required class="w-full px-3 py-2 rounded-lg border ...">
                        </div>
                        <div>
                            <label class="block text-sm font-medium mb-1">Last Name</label>
                            <input type="text" name="lastName" value="${staffData?.lastName || ''}" required class="w-full px-3 py-2 rounded-lg border ...">
                        </div>
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Job Title</label>
                        <input type="text" name="role" value="${staffData?.role || ''}" placeholder="e.g. Tour Guide, Manager" class="w-full px-3 py-2 rounded-lg border ...">
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Assign Role (permissions)</label>
                        <select name="roleId" class="w-full px-3 py-2 rounded-lg border ...">
                            <option value="">-- No role --</option>
                            ${roles.map(r => `<option value="${r.id}" ${staffData?.roleId === r.id ? 'selected' : ''}>${r.name}</option>`).join('')}
                        </select>
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Email</label>
                        <input type="email" name="email" value="${staffData?.email || ''}" class="w-full px-3 py-2 rounded-lg border ...">
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Phone</label>
                        <input type="text" name="phone" value="${staffData?.phone || ''}" class="w-full px-3 py-2 rounded-lg border ...">
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Password</label>
                        <input type="password" name="password" placeholder="Leave empty to keep current" class="w-full px-3 py-2 rounded-lg border ...">
                    </div>
                    <div class="flex gap-3 pt-4">
                        <button type="button" onclick="app.closeModal()" class="flex-1 px-4 py-2 border rounded-lg">Cancel</button>
                        <button type="submit" class="flex-1 px-4 py-2 bg-safari-600 text-white rounded-lg font-medium">Save</button>
                    </div>
                </form>
            </div>
        `;
        if (typeof lucide !== 'undefined') lucide.createIcons();
    }

    async saveStaff(e, staffId) {
        e.preventDefault();
        const formData = new FormData(e.target);
        const data = Object.fromEntries(formData.entries());
        // If password is empty and editing, remove it to avoid overwriting
        if (staffId && !data.password) delete data.password;
        try {
            if (staffId) {
                await db.updateStaff(staffId, data);
                this.showToast('Staff updated');
            } else {
                await db.addStaff(data);
                this.showToast('Staff added');
            }
            this.closeModal();
            this.renderStaff(document.getElementById('content-area'));
        } catch (err) {
            this.showToast('Error saving staff', 'error');
        }
    }

    async deleteStaff(id) {
        if (!this.hasPermission('delete_staff')) {
            this.showToast('You do not have permission to delete staff', 'error');
            return;
        }
        if (confirm('Delete this staff member?')) {
            try {
                await db.deleteStaff(id);
                this.showToast('Staff deleted');
                this.renderStaff(document.getElementById('content-area'));
            } catch (err) {
                this.showToast('Error', 'error');
            }
        }
    }

    // ---------------------------------------------------------------------
    //  POSTERS
    // ---------------------------------------------------------------------
    renderPosters(container) {
        const posters = db.getPosters();
        container.innerHTML = `
            <div class="fade-in space-y-4">
                <div class="flex justify-between items-center">
                    <h2 class="text-2xl font-bold">Posters</h2>
                    <button onclick="app.showPosterModal()" class="px-4 py-2 bg-safari-600 text-white rounded-lg flex items-center gap-2">
                        <i data-lucide="plus" class="w-5 h-5"></i> Add Poster
                    </button>
                </div>
                <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                    ${posters.map(p => `
                        <div class="bg-white dark:bg-gray-800 rounded-xl shadow-sm p-4 border">
                            <img src="${p.imageUrl || 'http://static.photos/technology/320x240/1'}" class="w-full h-48 object-cover rounded-lg mb-3">
                            <h3 class="font-bold text-gray-800 dark:text-white">${p.title}</h3>
                            <p class="text-xs text-gray-500">${p.validityStart || ''} - ${p.validityEnd || ''}</p>
                            <div class="flex gap-2 mt-2">
                                <button onclick="app.showPosterModal('${p.id}')" class="text-blue-600"><i data-lucide="edit" class="w-4 h-4"></i></button>
                                <button onclick="app.deletePoster('${p.id}')" class="text-red-600"><i data-lucide="trash-2" class="w-4 h-4"></i></button>
                            </div>
                        </div>
                    `).join('')}
                </div>
            </div>
        `;
    }

    showPosterModal(posterId = null) {
        const poster = posterId ? db.getPosters().find(p => p.id === posterId) : null;
        const modal = document.getElementById('modal-container');
        modal.classList.remove('hidden');
        modal.innerHTML = `
            <div class="bg-white dark:bg-gray-800 rounded-xl shadow-2xl max-w-md w-full m-4">
                <div class="p-6 border-b flex justify-between">
                    <h3 class="text-xl font-bold">${poster ? 'Edit' : 'Add'} Poster</h3>
                    <button onclick="app.closeModal()" class="p-2"><i data-lucide="x" class="w-6 h-6"></i></button>
                </div>
                <form onsubmit="app.savePoster(event, '${posterId || ''}')" class="p-6 space-y-4">
                    <div>
                        <label class="block text-sm font-medium mb-1">Title</label>
                        <input type="text" name="title" value="${poster?.title || ''}" required class="w-full px-3 py-2 rounded-lg border ...">
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Image URL</label>
                        <input type="url" name="imageUrl" value="${poster?.imageUrl || ''}" class="w-full px-3 py-2 rounded-lg border ...">
                    </div>
                    <div class="grid grid-cols-2 gap-4">
                        <div>
                            <label class="block text-sm font-medium mb-1">Valid From</label>
                            <input type="date" name="validityStart" value="${poster?.validityStart || ''}" class="w-full px-3 py-2 rounded-lg border ...">
                        </div>
                        <div>
                            <label class="block text-sm font-medium mb-1">Valid To</label>
                            <input type="date" name="validityEnd" value="${poster?.validityEnd || ''}" class="w-full px-3 py-2 rounded-lg border ...">
                        </div>
                    </div>
                    <div class="flex gap-3 pt-4">
                        <button type="button" onclick="app.closeModal()" class="flex-1 px-4 py-2 border rounded-lg">Cancel</button>
                        <button type="submit" class="flex-1 px-4 py-2 bg-safari-600 text-white rounded-lg font-medium">Save</button>
                    </div>
                </form>
            </div>
        `;
        if (typeof lucide !== 'undefined') lucide.createIcons();
    }

    async savePoster(e, posterId) {
        e.preventDefault();
        if (!this.hasPermission('create_posters')) {
            this.showToast('You do not have permission to create posters', 'error');
            return;
        }
        const form = e.target;
        const formData = new FormData(form);
        const data = Object.fromEntries(formData.entries());
        try {
            if (posterId) {
                await db.updatePoster(posterId, data);
                this.showToast('Poster updated');
            } else {
                await db.addPoster(data);
                this.showToast('Poster added');
            }
            this.closeModal();
            this.renderPosters(document.getElementById('content-area'));
        } catch (err) {
            this.showToast('Error', 'error');
        }
    }

    async deletePoster(id) {
        if (!this.hasPermission('delete_posters')) {
            this.showToast('You do not have permission to delete posters', 'error');
            return;
        }
        if (confirm('Delete this poster?')) {
            await db.deletePoster(id);
            this.renderPosters(document.getElementById('content-area'));
        }
    }

    // ---------------------------------------------------------------------
    //  TASKS (REMINDERS)
    // ---------------------------------------------------------------------
    renderTasks(container) {
        const tasks = db.getTasks();
        container.innerHTML = `
            <div class="fade-in space-y-4">
                <div class="flex justify-between items-center">
                    <h2 class="text-2xl font-bold">Reminders</h2>
                    <button onclick="app.showTaskModal()" class="px-4 py-2 bg-safari-600 text-white rounded-lg flex items-center gap-2">
                        <i data-lucide="plus" class="w-5 h-5"></i> New Reminder
                    </button>
                </div>
                <div class="bg-white dark:bg-gray-800 rounded-xl shadow-sm p-4 space-y-2">
                    ${tasks.length === 0 ? '<p class="text-center text-gray-500">No reminders yet.</p>' : tasks.map(task => `
                        <div class="flex items-center justify-between p-3 border rounded-lg ${task.status === 'completed' ? 'opacity-50' : ''}">
                            <div>
                                <p class="font-medium ${task.status === 'completed' ? 'line-through' : ''}">${task.title}</p>
                                <p class="text-xs text-gray-500">Due: ${task.dueDate} ${task.status === 'completed' ? '(Done)' : ''}</p>
                            </div>
                            <div class="flex gap-2">
                                <button onclick="app.showTaskModal('${task.id}')" class="text-blue-600"><i data-lucide="edit" class="w-4 h-4"></i></button>
                                <button onclick="app.completeTask('${task.id}')" class="text-green-600"><i data-lucide="check-circle" class="w-4 h-4"></i></button>
                                <button onclick="app.deleteTask('${task.id}')" class="text-red-600"><i data-lucide="trash-2" class="w-4 h-4"></i></button>
                            </div>
                        </div>
                    `).join('')}
                </div>
            </div>
        `;
    }

    showTaskModal(taskId = null) {
        const task = taskId ? db.getTasks().find(t => t.id === taskId) : null;
        const modal = document.getElementById('modal-container');
        modal.classList.remove('hidden');
        modal.innerHTML = `
            <div class="bg-white dark:bg-gray-800 rounded-xl shadow-2xl max-w-md w-full m-4">
                <div class="p-6 border-b flex justify-between">
                    <h3 class="text-xl font-bold">${task ? 'Edit' : 'New'} Reminder</h3>
                    <button onclick="app.closeModal()" class="p-2"><i data-lucide="x" class="w-6 h-6"></i></button>
                </div>
                <form onsubmit="app.saveTask(event, '${taskId || ''}')" class="p-6 space-y-4">
                    <div>
                        <label class="block text-sm font-medium mb-1">Title</label>
                        <input type="text" name="title" value="${task?.title || ''}" required class="w-full px-3 py-2 rounded-lg border ...">
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Due Date</label>
                        <input type="date" name="dueDate" value="${task?.dueDate || ''}" required class="w-full px-3 py-2 rounded-lg border ...">
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Description</label>
                        <textarea name="description" rows="2" class="w-full px-3 py-2 rounded-lg border ...">${task?.description || ''}</textarea>
                    </div>
                    <div class="flex gap-3 pt-4">
                        <button type="button" onclick="app.closeModal()" class="flex-1 px-4 py-2 border rounded-lg">Cancel</button>
                        <button type="submit" class="flex-1 px-4 py-2 bg-safari-600 text-white rounded-lg font-medium">Save</button>
                    </div>
                </form>
            </div>
        `;
        if (typeof lucide !== 'undefined') lucide.createIcons();
    }

    async saveTask(e, taskId) {
        e.preventDefault();
        const formData = new FormData(e.target);
        const data = Object.fromEntries(formData.entries());
        try {
            if (taskId) {
                await db.updateTask(taskId, data);
                this.showToast('Reminder updated');
            } else {
                await db.addTask(data);
                this.showToast('Reminder added');
            }
            this.closeModal();
            this.renderTasks(document.getElementById('content-area'));
        } catch (err) {
            this.showToast('Error', 'error');
        }
    }

    async deleteTask(id) {
        if (confirm('Delete this reminder?')) {
            await db.deleteTask(id);
            this.renderTasks(document.getElementById('content-area'));
        }
    }

    // ---------------------------------------------------------------------
    //  QUOTES
    // ---------------------------------------------------------------------
    renderQuotes(container) {
        if (!this.hasPermission('manage_quotes')) {
            this.showToast('You do not have permission to view quotes', 'error');
            return;
        }
        const quotes = this.getVisibleQuotes();
        const staff = db.getStaff() || [];

        // More detailed rendering similar to earlier snippet but without truncation
        container.innerHTML = `
            <div class="fade-in space-y-6">
                <div class="flex justify-between items-center">
                    <h2 class="text-xl font-bold text-gray-800 dark:text-white">Client Requests</h2>
                    ${this.canCreateQuotes() ? `
                    <button onclick="app.showManualQuoteModal()" class="px-4 py-2 bg-safari-600 text-white rounded-lg flex items-center gap-2">
                        <i data-lucide="plus" class="w-5 h-5"></i> New Request
                    </button>
                    ` : ''}
                </div>
                <div class="space-y-3" id="quotes-card-list">
                    ${quotes.map(q => {
                        const statusColor = {
                            pending: 'bg-gray-100 text-gray-800',
                            quote_done: 'bg-blue-100 text-blue-800',
                            followed_up: 'bg-yellow-100 text-yellow-800',
                            confirmed: 'bg-green-100 text-green-800',
                            lost: 'bg-red-100 text-red-800'
                        };
                        const s = (q.status || 'pending').toLowerCase();
                        return `
                        <div class="bg-white dark:bg-gray-800 rounded-xl shadow-sm border p-4" data-quote-id="${q.id}">
                            <div class="flex justify-between items-start">
                                <div>
                                    <p class="font-bold">${this.safeStr(q.customerName) || 'N/A'}</p>
                                    <p class="text-sm text-gray-500">${this.safeStr(q.tourName)}</p>
                                </div>
                                <span class="px-2 py-1 rounded-full text-xs font-bold ${statusColor[s] || 'bg-gray-100'}">
                                    ${s.replace('_',' ').toUpperCase()}
                                </span>
                            </div>
                            <div class="mt-2 flex gap-2 flex-wrap">
                                ${this._getQuoteNextActions(q).map(a => `
                                    <button onclick="app.changeQuoteStatus('${q.id}', '${a.status}')"
                                        class="px-2 py-1 rounded text-xs font-semibold ${a.class}">
                                        ${a.label}
                                    </button>
                                `).join('')}
                                ${this.canCreateQuotes() ? `<button onclick="app.showReassignQuoteModal('${q.id}')" class="px-2 py-1 rounded text-xs bg-gray-100 hover:bg-gray-200"><i data-lucide="user-plus" class="w-3 h-3 inline"></i> Reassign</button>` : ''}
                            </div>
                        </div>
                        `;
                    }).join('') || '<p class="text-center text-gray-500">No quotes</p>'}
                </div>
            </div>
        `;
        if (typeof lucide !== 'undefined') lucide.createIcons();
    }

    _getQuoteStatusBgColor(status) {
        const map = {
            pending: 'bg-gray-500',
            quote_done: 'bg-blue-500',
            followed_up: 'bg-yellow-500',
            confirmed: 'bg-green-500',
            lost: 'bg-red-500'
        };
        return map[(status || 'pending').toLowerCase()] || 'bg-gray-500';
    }

    _getQuoteNextActions(quote) {
        const status = (quote.status || 'pending').toLowerCase();
        const actions = [];
        if (status === 'pending') {
            actions.push({ status: 'quote_done', label: 'Quote Done', class: 'bg-blue-100 text-blue-700 hover:bg-blue-200' });
            actions.push({ status: 'lost', label: 'Lost', class: 'bg-red-100 text-red-700 hover:bg-red-200' });
        } else if (status === 'quote_done') {
            actions.push({ status: 'followed_up', label: 'Followed Up', class: 'bg-yellow-100 text-yellow-700 hover:bg-yellow-200' });
            actions.push({ status: 'confirmed', label: 'Confirmed', class: 'bg-green-100 text-green-700 hover:bg-green-200' });
            actions.push({ status: 'lost', label: 'Lost', class: 'bg-red-100 text-red-700 hover:bg-red-200' });
        } else if (status === 'followed_up') {
            actions.push({ status: 'confirmed', label: 'Confirmed', class: 'bg-green-100 text-green-700 hover:bg-green-200' });
            actions.push({ status: 'lost', label: 'Lost', class: 'bg-red-100 text-red-700 hover:bg-red-200' });
        } else if (status === 'lost') {
            actions.push({ status: 'pending', label: 'Reopen', class: 'bg-gray-100 text-gray-700 hover:bg-gray-200' });
        }
        return actions;
    }

    showReassignQuoteModal(quoteId) {
        if (!this.canCreateQuotes()) {
            this.showToast('Only managers can reassign quotes', 'error');
            return;
        }
        const staff = db.getStaff();
        const quote = db.getQuotes().find(q => q.id === quoteId);
        const modal = document.getElementById('modal-container');
        modal.classList.remove('hidden');
        modal.innerHTML = `
            <div class="bg-white dark:bg-gray-800 rounded-xl shadow-2xl max-w-md w-full m-4">
                <div class="p-6 border-b flex justify-between">
                    <h3 class="text-xl font-bold">Reassign Quote</h3>
                    <button onclick="app.closeModal()" class="p-2"><i data-lucide="x" class="w-6 h-6"></i></button>
                </div>
                <div class="p-6 space-y-4">
                    <p class="text-sm">Quote: ${quoteId}</p>
                    <select id="reassign-staff-select" class="w-full px-3 py-2 rounded-lg border ...">
                        <option value="">Unassigned</option>
                        ${staff.map(s => `<option value="${s.id}" ${quote?.assignedTo === s.id ? 'selected' : ''}>${s.firstName} ${s.lastName} (${s.role})</option>`).join('')}
                    </select>
                    <div class="flex gap-3">
                        <button onclick="app.closeModal()" class="flex-1 px-4 py-2 border rounded-lg">Cancel</button>
                        <button onclick="app.assignQuoteToStaff('${quoteId}', document.getElementById('reassign-staff-select').value); app.closeModal()" class="flex-1 px-4 py-2 bg-safari-600 text-white rounded-lg">Assign</button>
                    </div>
                </div>
            </div>
        `;
        if (typeof lucide !== 'undefined') lucide.createIcons();
    }

    async assignQuoteToStaff(quoteId, staffId) {
        const staff = db.getStaff();
        let assignedToName = 'Unassigned';
        if (staffId) {
            const s = staff.find(s => s.id === staffId);
            if (s) assignedToName = `${s.firstName} ${s.lastName}`;
        }
        try {
            await db.updateQuote(quoteId, { assignedTo: staffId, assignedToName });
            this.showToast('Quote reassigned');
            this.renderQuotes(document.getElementById('content-area'));
        } catch (err) {
            this.showToast('Error', 'error');
        }
    }

    async changeQuoteStatus(quoteId, newStatus) {
        try {
            await db.updateQuote(quoteId, { status: newStatus });
            this.showToast(`Status changed to ${newStatus.replace('_',' ')}`);
            this.renderQuotes(document.getElementById('content-area'));
        } catch (err) {
            this.showToast('Error', 'error');
        }
    }

    showManualQuoteModal() {
        if (!this.canCreateQuotes()) {
            this.showToast('Only managers can create quotes', 'error');
            return;
        }
        const staff = db.getStaff();
        const modal = document.getElementById('modal-container');
        modal.classList.remove('hidden');
        modal.innerHTML = `
            <div class="bg-white dark:bg-gray-800 rounded-xl shadow-2xl max-w-md w-full m-4 max-h-[90vh] overflow-y-auto">
                <div class="p-6 border-b flex justify-between">
                    <h3 class="text-xl font-bold">New Client Request</h3>
                    <button onclick="app.closeModal()" class="p-2"><i data-lucide="x" class="w-6 h-6"></i></button>
                </div>
                <form onsubmit="app.saveManualQuote(event)" class="p-6 space-y-4">
                    <div>
                        <label class="block text-sm font-medium mb-1">Client Name <span class="text-red-500">*</span></label>
                        <input type="text" name="customerName" required class="w-full px-3 py-2 rounded-lg border ...">
                    </div>
                    <div class="grid grid-cols-2 gap-4">
                        <div>
                            <label class="block text-sm font-medium mb-1">Phone</label>
                            <input type="tel" name="customerPhone" class="w-full px-3 py-2 rounded-lg border ...">
                        </div>
                        <div>
                            <label class="block text-sm font-medium mb-1">Email</label>
                            <input type="email" name="customerEmail" class="w-full px-3 py-2 rounded-lg border ...">
                        </div>
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Destination</label>
                        <input type="text" name="tourName" class="w-full px-3 py-2 rounded-lg border ...">
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Assign To</label>
                        <select name="assignedTo" required class="w-full px-3 py-2 rounded-lg border ...">
                            <option value="">-- Select Staff --</option>
                            ${staff.map(s => `<option value="${s.id}">${s.firstName} ${s.lastName}</option>`).join('')}
                        </select>
                    </div>
                    <div>
                        <label class="block text-sm font-medium mb-1">Notes</label>
                        <textarea name="notes" rows="2" class="w-full px-3 py-2 rounded-lg border ..."></textarea>
                    </div>
                    <div class="flex gap-3 pt-4">
                        <button type="button" onclick="app.closeModal()" class="flex-1 px-4 py-2 border rounded-lg">Cancel</button>
                        <button type="submit" class="flex-1 px-4 py-2 bg-safari-600 text-white rounded-lg font-medium">Save</button>
                    </div>
                </form>
            </div>
        `;
        if (typeof lucide !== 'undefined') lucide.createIcons();
    }

    async saveManualQuote(e) {
        e.preventDefault();
        const formData = new FormData(e.target);
        const data = Object.fromEntries(formData.entries());
        try {
            await db.createManualQuote(data);
            this.showToast('Client request recorded');
            this.closeModal();
            this.renderQuotes(document.getElementById('content-area'));
        } catch (err) {
            this.showToast('Error', 'error');
        }
    }

    // ---------------------------------------------------------------------
    //  INVOICES
    // ---------------------------------------------------------------------
    renderInvoices(container) {
        const invoices = db.getInvoices();
        container.innerHTML = `
            <div class="fade-in space-y-4">
                <div class="flex justify-between items-center">
                    <h2 class="text-2xl font-bold">Invoices</h2>
                    <button onclick="app.renderQuotes(document.getElementById('content-area'))" class="text-sm text-safari-600">Back to Quotes</button>
                </div>
                <div class="bg-white dark:bg-gray-800 rounded-xl shadow-sm overflow-hidden">
                    <table class="w-full text-sm text-left">
                        <thead class="bg-gray-50 dark:bg-gray-700">
                            <tr>
                                <th class="px-6 py-3">ID</th>
                                <th class="px-6 py-3">Customer</th>
                                <th class="px-6 py-3">Total</th>
                                <th class="px-6 py-3">Paid</th>
                                <th class="px-6 py-3">Balance</th>
                                <th class="px-6 py-3">Status</th>
                                <th class="px-6 py-3">Actions</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y">
                            ${invoices.map(inv => `
                                <tr>
                                    <td class="px-6 py-4 font-medium">${inv.id}</td>
                                    <td class="px-6 py-4">${inv.customerName || 'N/A'}</td>
                                    <td class="px-6 py-4">${this.formatMoney(inv.total)}</td>
                                    <td class="px-6 py-4">${this.formatMoney(inv.paidAmount)}</td>
                                    <td class="px-6 py-4">${this.formatMoney(inv.balance)}</td>
                                    <td class="px-6 py-4"><span class="px-2 py-1 rounded-full text-xs font-medium ${inv.status === 'paid' ? 'bg-green-100 text-green-800' : 'bg-yellow-100 text-yellow-800'}">${inv.status}</span></td>
                                    <td class="px-6 py-4">
                                        <button onclick="app.printInvoice('${inv.id}')" class="p-1 hover:text-purple-600"><i data-lucide="printer" class="w-4 h-4"></i></button>
                                    </td>
                                </tr>
                            `).join('') || '<tr><td colspan="7" class="px-6 py-4 text-center">No invoices</td></tr>'}
                        </tbody>
                    </table>
                </div>
            </div>
        `;
    }

    // ---------------------------------------------------------------------
    //  SETTINGS
    // ---------------------------------------------------------------------
    renderSettings(container) {
        const settings = db.data.settings || {};
        container.innerHTML = `
            <div class="fade-in space-y-4 max-w-lg">
                <h2 class="text-2xl font-bold">Settings</h2>
                <div class="bg-white dark:bg-gray-800 rounded-xl shadow-sm p-6 space-y-4">
                    <form onsubmit="app.saveSettings(event)" class="space-y-4">
                        <div>
                            <label class="block text-sm font-medium mb-1">Company Name</label>
                            <input type="text" name="companyName" value="${settings.companyName || ''}" class="w-full px-3 py-2 rounded-lg border ...">
                        </div>
                        <div>
                            <label class="block text-sm font-medium mb-1">Email</label>
                            <input type="email" name="email" value="${settings.email || ''}" class="w-full px-3 py-2 rounded-lg border ...">
                        </div>
                        <div>
                            <label class="block text-sm font-medium mb-1">Phone</label>
                            <input type="text" name="phone" value="${settings.phone || ''}" class="w-full px-3 py-2 rounded-lg border ...">
                        </div>
                        <div>
                            <label class="block text-sm font-medium mb-1">Currency</label>
                            <select name="currency" class="w-full px-3 py-2 rounded-lg border ...">
                                <option value="KES" ${settings.currency === 'KES' ? 'selected' : ''}>KES</option>
                                <option value="USD" ${settings.currency === 'USD' ? 'selected' : ''}>USD</option>
                                <option value="EUR" ${settings.currency === 'EUR' ? 'selected' : ''}>EUR</option>
                            </select>
                        </div>
                        <div>
                            <label class="block text-sm font-medium mb-1">Tax Rate (%)</label>
                            <input type="number" step="0.1" name="taxRate" value="${settings.taxRate || 0}" class="w-full px-3 py-2 rounded-lg border ...">
                        </div>
                        <button type="submit" class="px-4 py-2 bg-safari-600 text-white rounded-lg font-medium">Save Settings</button>
                    </form>
                </div>
            </div>
        `;
    }

    async saveSettings(e) {
        e.preventDefault();
        const formData = new FormData(e.target);
        const data = Object.fromEntries(formData.entries());
        data.taxRate = parseFloat(data.taxRate) || 0;
        try {
            await db.updateSettings(data);
            this.showToast('Settings updated');
        } catch (err) {
            this.showToast('Error', 'error');
        }
    }

    // ---------------------------------------------------------------------
    //  ADMIN & PASSWORD VAULT & FINANCES (simplified)
    // ---------------------------------------------------------------------
    renderAdminDashboard(container) {
        container.innerHTML = `
            <div class="fade-in space-y-4">
                <h2 class="text-2xl font-bold">Administration</h2>
                <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <button onclick="app.verifyAccessAndNavigate('passwords','manage_passwords')" class="bg-white dark:bg-gray-800 p-6 rounded-xl shadow-sm border hover:border-safari-500 transition-colors">
                        <i data-lucide="lock" class="w-8 h-8 mb-2 text-savanna-500"></i>
                        <h3 class="font-bold">Password Vault</h3>
                        <p class="text-sm text-gray-500">Store company credentials</p>
                    </button>
                    <button onclick="app.verifyAccessAndNavigate('finances','view_finances')" class="bg-white dark:bg-gray-800 p-6 rounded-xl shadow-sm border hover:border-safari-500 transition-colors">
                        <i data-lucide="bar-chart-2" class="w-8 h-8 mb-2 text-blue-500"></i>
                        <h3 class="font-bold">Financial Reports</h3>
                        <p class="text-sm text-gray-500">View profit & loss</p>
                    </button>
                    <button onclick="app.verifyAccessAndNavigate('roles','manage_roles')" class="bg-white dark:bg-gray-800 p-6 rounded-xl shadow-sm border hover:border-safari-500 transition-colors">
                        <i data-lucide="user-cog" class="w-8 h-8 mb-2 text-green-500"></i>
                        <h3 class="font-bold">Role Management</h3>
                        <p class="text-sm text-gray-500">Manage permissions</p>
                    </button>
                </div>
            </div>
        `;
        if (typeof lucide !== 'undefined') lucide.createIcons();
    }

    renderRolesManagement(container) {
        const roles = db.getRoles();
        container.innerHTML = `
            <div class="fade-in space-y-4">
                <div class="flex items-center gap-2 mb-4">
                    <button onclick="app.renderAdminDashboard(document.getElementById('content-area'))" class="text-safari-600 hover:text-safari-700 font-medium">
                        <i data-lucide="arrow-left" class="w-5 h-5 inline"></i> Back to Admin
                    </button>
                </div>
                <div class="flex justify-between items-center">
                    <h2 class="text-2xl font-bold">Manage Roles</h2>
                    <button onclick="app.showRoleModal()" class="px-4 py-2 bg-safari-600 text-white rounded-lg flex items-center gap-2">
                        <i data-lucide="plus" class="w-5 h-5"></i> Create Role
                    </button>
                </div>
                <div class="grid grid-cols-1 gap-4">
                    ${roles.length === 0 ? '<p class="text-gray-500">No roles defined.</p>' : roles.map(role => `
                        <div class="bg-white dark:bg-gray-800 rounded-xl p-6 shadow-sm border">
                            <div class="flex justify-between items-start mb-3">
                                <div>
                                    <h3 class="font-bold">${this.safeStr(role.name)}</h3>
                                    <p class="text-xs text-gray-500">${role.id}</p>
                                </div>
                                <div class="flex gap-2">
                                    <button onclick="app.editRole('${role.id}')" class="p-2 text-blue-600"><i data-lucide="edit" class="w-4 h-4"></i></button>
                                    <button onclick="app.deleteRole('${role.id}')" class="p-2 text-red-600"><i data-lucide="trash-2" class="w-4 h-4"></i></button>
                                </div>
                            </div>
                            <div class="flex flex-wrap gap-1">
                                ${role.permissions.map(p => `<span class="px-2 py-0.5 bg-gray-100 dark:bg-gray-700 rounded text-xs font-mono text-gray-700 dark:text-gray-300">${p}</span>`).join('')}
                            </div>
                        </div>
                    `).join('')}
                </div>
            </div>
        `;
        if (typeof lucide !== 'undefined') lucide.createIcons();
    }

    showRoleModal(roleId = null) {
        const role = roleId ? db.getRoles().find(r => r.id === roleId) : null;
        const allPermissions = [
            'manage_users','create_user','edit_user','delete_user','change_password',
            'manage_roles','create_role','edit_role','delete_role',
            'manage_bookings','create_booking','edit_booking','delete_booking',
            'manage_payments','create_payment','edit_payment','delete_payment',
            'create_invoice','manage_invoices','edit_invoice',
            'create_quote','manage_quotes','edit_quote',
            'view_reports','view_finances','export_data','view_statistics',
            'manage_staff','create_staff','edit_staff','delete_staff',
            'manage_media','download_media','delete_media',
            'manage_passwords','add_password','edit_password','delete_password',
            'manage_tasks','create_task','edit_task','delete_task',
            'create_posters','manage_posters','delete_posters',
            'access_admin','manage_admin',
            'manage_attendance','manage_leave','manage_payroll','manage_hrm',
            'manage_expenses','manage_customers','view_calendar',
            'manage_ai_assistant','manage_company_passwords'
        ];
        const selected = role?.permissions || [];
        const modal = document.getElementById('modal-container');
        modal.classList.remove('hidden');
        modal.innerHTML = `
            <div class="bg-white dark:bg-gray-800 rounded-xl shadow-2xl max-w-lg w-full m-4 max-h-[90vh] overflow-y-auto">
                <div class="p-6 border-b flex justify-between">
                    <h3 class="text-xl font-bold">${role ? 'Edit' : 'Create'} Role</h3>
                    <button onclick="app.closeModal()" class="p-2"><i data-lucide="x" class="w-6 h-6"></i></button>
                </div>
                <form onsubmit="app.saveRole(event, '${roleId || ''}')" class="p-6 space-y-4">
                    <div>
                        <label class="block text-sm font-medium mb-1">Role Name</label>
                        <input type="text" name="name" value="${role?.name || ''}" required class="w-full px-3 py-2 rounded-lg border ...">
                    </div>
                    <label class="block text-sm font-medium mb-1">Permissions</label>
                    <div class="grid grid-cols-2 gap-2 max-h-60 overflow-y-auto border rounded-lg p-2">
                        ${allPermissions.map(perm => `
                            <label class="flex items-center gap-2 text-sm">
                                <input type="checkbox" name="permissions" value="${perm}" ${selected.includes(perm) ? 'checked' : ''}>
                                ${perm.replace(/_/g, ' ')}
                            </label>
                        `).join('')}
                    </div>
                    <div class="flex gap-3 pt-4">
                        <button type="button" onclick="app.closeModal()" class="flex-1 px-4 py-2 border rounded-lg">Cancel</button>
                        <button type="submit" class="flex-1 px-4 py-2 bg-safari-600 text-white rounded-lg font-medium">Save</button>
                    </div>
                </form>
            </div>
        `;
        if (typeof lucide !== 'undefined') lucide.createIcons();
    }

    async saveRole(e, roleId) {
        e.preventDefault();
        const formData = new FormData(e.target);
        const name = formData.get('name');
        const permissions = formData.getAll('permissions');
        try {
            if (roleId) {
                await db.updateRole(roleId, { name, permissions });
                this.showToast('Role updated');
            } else {
                await db.addRole({ name, permissions });
                this.showToast('Role created');
            }
            this.closeModal();
            this.renderRolesManagement(document.getElementById('content-area'));
        } catch (err) {
            this.showToast('Error saving role', 'error');
        }
    }

    async deleteRole(id) {
        if (confirm('Delete this role? Users with this role will lose those permissions.')) {
            await db.deleteRole(id);
            this.renderRolesManagement(document.getElementById('content-area'));
        }
    }

    // ---------------------------------------------------------------------
    //  HRM STUBS (simplified)
    // ---------------------------------------------------------------------
    renderHRM(container) {
        container.innerHTML = `
            <div class="fade-in space-y-4">
                <h2 class="text-2xl font-bold">HR Management</h2>
                <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <button onclick="app.navigate('hrm-attendance')" class="bg-white dark:bg-gray-800 p-6 rounded-xl shadow-sm border">
                        <i data-lucide="clock" class="w-8 h-8 mb-2"></i>
                        <h3 class="font-bold">Attendance</h3>
                    </button>
                    <button onclick="app.navigate('hrm-leave')" class="bg-white dark:bg-gray-800 p-6 rounded-xl shadow-sm border">
                        <i data-lucide="calendar-off" class="w-8 h-8 mb-2"></i>
                        <h3 class="font-bold">Leave</h3>
                    </button>
                    <button onclick="app.navigate('hrm-payroll')" class="bg-white dark:bg-gray-800 p-6 rounded-xl shadow-sm border">
                        <i data-lucide="dollar-sign" class="w-8 h-8 mb-2"></i>
                        <h3 class="font-bold">Payroll</h3>
                    </button>
                </div>
            </div>
        `;
    }

    renderHRMAttendance(container) {
        container.innerHTML = `<div class="fade-in p-4"><h2 class="text-2xl font-bold">Attendance</h2><p class="text-gray-500">Attendance module coming soon.</p></div>`;
    }

    renderHRMLeave(container) {
        container.innerHTML = `<div class="fade-in p-4"><h2 class="text-2xl font-bold">Leave Requests</h2><p class="text-gray-500">Leave module coming soon.</p></div>`;
    }

    renderHRMPayroll(container) {
        container.innerHTML = `<div class="fade-in p-4"><h2 class="text-2xl font-bold">Payroll</h2><p class="text-gray-500">Payroll module coming soon.</p></div>`;
    }

    // ---------------------------------------------------------------------
    //  CALENDAR, ANALYSIS, AI ASSISTANT (stubs)
    // ---------------------------------------------------------------------
    renderCalendar(container) {
        container.innerHTML = `<div class="fade-in p-4"><h2 class="text-2xl font-bold">Calendar</h2><p class="text-gray-500">Calendar view coming soon.</p></div>`;
    }

    renderAnalysis(container) {
        container.innerHTML = `<div class="fade-in p-4"><h2 class="text-2xl font-bold">Performance Analysis</h2><p class="text-gray-500">Analysis charts coming soon.</p></div>`;
    }

    renderAIAssistant(container) {
        container.innerHTML = `<div class="fade-in p-4"><h2 class="text-2xl font-bold">AI Assistant</h2><p class="text-gray-500">AI chatbot coming soon.</p></div>`;
    }

    // ---------------------------------------------------------------------
    //  OTP (placeholder for sensitive actions)
    // ---------------------------------------------------------------------
    requestOTP(callback) {
        // For simplicity, just invoke callback immediately; real OTP flow would be here.
        if (callback) callback();
    }

    // ---------------------------------------------------------------------
    //  EXPORT DATA
    // ---------------------------------------------------------------------
    exportData() {
        db.exportToJSON();
        this.showToast('Backup downloaded');
    }

    // ---------------------------------------------------------------------
    //  MODAL HELPER
    // ---------------------------------------------------------------------
    closeModal() {
        const modal = document.getElementById('modal-container');
        if (modal) {
            modal.classList.add('hidden');
            modal.innerHTML = '';
        }
    }
}