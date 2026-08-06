<?php
// Run this file once to create all tables, then delete it for security
require_once 'config.php';

$tables = [
    "CREATE TABLE IF NOT EXISTS settings (
        id INT(1) PRIMARY KEY DEFAULT 1,
        company_name VARCHAR(255) DEFAULT 'Tourluxia Safaris',
        currency VARCHAR(10) DEFAULT 'USD',
        tax_rate DECIMAL(10,2) DEFAULT 0,
        email VARCHAR(255) DEFAULT 'info@tourluxiasafaris.co.ke',
        phone VARCHAR(50) DEFAULT '+25769690874',
        address VARCHAR(500) DEFAULT 'Muthaiga business center, Nairobi',
        tax_id VARCHAR(100) DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
    )",
    
    "CREATE TABLE IF NOT EXISTS bookings (
        id VARCHAR(50) PRIMARY KEY,
        customer_id VARCHAR(50),
        first_name VARCHAR(100),
        last_name VARCHAR(100),
        customer_name VARCHAR(200),
        email VARCHAR(255),
        phone VARCHAR(50),
        tour_id VARCHAR(50),
        tour_name VARCHAR(200),
        duration VARCHAR(50),
        price_per_person DECIMAL(10,2),
        package_cost DECIMAL(10,2) DEFAULT 0,
        start_date DATE,
        end_date DATE,
        adults INT DEFAULT 1,
        kids INT DEFAULT 0,
        total_guests INT DEFAULT 1,
        total_price DECIMAL(10,2),
        profit DECIMAL(10,2) DEFAULT 0,
        status VARCHAR(50) DEFAULT 'pending',
        notes TEXT,
        created_by VARCHAR(50),
        created_by_name VARCHAR(200),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        -- Room configuration fields
        double_sharing_adults INT DEFAULT 0,
        double_sharing_price DECIMAL(10,2) DEFAULT 0,
        triple_sharing_adults INT DEFAULT 0,
        triple_sharing_price DECIMAL(10,2) DEFAULT 0,
        single_room_adults INT DEFAULT 0,
        single_room_price DECIMAL(10,2) DEFAULT 0,
        child_sharing_count INT DEFAULT 0,
        child_sharing_price DECIMAL(10,2) DEFAULT 0,
        child_own_room_count INT DEFAULT 0,
        child_own_room_price DECIMAL(10,2) DEFAULT 0,
        child_ages VARCHAR(100) DEFAULT '',
        hotel_name VARCHAR(255) DEFAULT '',
        inclusions TEXT,
        exclusions TEXT
    )",
    
    "CREATE TABLE IF NOT EXISTS booking_expenses (
        id VARCHAR(50) PRIMARY KEY,
        booking_id VARCHAR(50),
        expense_type VARCHAR(100), -- e.g., 'fuel', 'meals', 'park_fees', 'guide_bonus', 'vehicle_maintenance'
        description TEXT,
        amount DECIMAL(10,2),
        receipt_url VARCHAR(500),
        status VARCHAR(50) DEFAULT 'pending', -- pending, approved, rejected
        requested_by VARCHAR(50),
        requested_by_name VARCHAR(200),
        approved_by VARCHAR(50),
        approved_by_name VARCHAR(200),
        approved_at TIMESTAMP NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (booking_id) REFERENCES bookings(id) ON DELETE CASCADE
    )",
    
    "CREATE TABLE IF NOT EXISTS company_expenses (
        id VARCHAR(50) PRIMARY KEY,
        expense_type VARCHAR(100),
        description TEXT,
        amount DECIMAL(10,2),
        expense_date DATE,
        receipt_url VARCHAR(500),
        status VARCHAR(50) DEFAULT 'pending',
        requested_by VARCHAR(50),
        requested_by_name VARCHAR(200),
        approved_by VARCHAR(50),
        approved_by_name VARCHAR(200),
        approved_at TIMESTAMP NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )",
    
    "CREATE TABLE IF NOT EXISTS tours (
        id VARCHAR(50) PRIMARY KEY,
        name VARCHAR(200),
        description TEXT,
        duration VARCHAR(50),
        max_guests INT DEFAULT 10,
        price DECIMAL(10,2),
        status VARCHAR(50) DEFAULT 'active',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )",
    
    "CREATE TABLE IF NOT EXISTS customers (
        id VARCHAR(50) PRIMARY KEY,
        first_name VARCHAR(100),
        last_name VARCHAR(100),
        email VARCHAR(255),
        phone VARCHAR(50),
        nationality VARCHAR(100),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )",
    
    "CREATE TABLE IF NOT EXISTS staff (
        id VARCHAR(50) PRIMARY KEY,
        first_name VARCHAR(100),
        last_name VARCHAR(100),
        role VARCHAR(100),
        email VARCHAR(255),
        phone VARCHAR(50),
        password VARCHAR(255) DEFAULT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )",
    
    "CREATE TABLE IF NOT EXISTS payments (
        id VARCHAR(50) PRIMARY KEY,
        booking_id VARCHAR(50),
        invoice_id VARCHAR(50),
        amount DECIMAL(10,2),
        method VARCHAR(100),
        payment_date DATE,
        notes TEXT,
        recorded_by VARCHAR(255) DEFAULT '',
        recorded_by_name VARCHAR(255) DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )",
    
    "CREATE TABLE IF NOT EXISTS quotes (
        id VARCHAR(50) PRIMARY KEY,
        booking_id VARCHAR(50),
        customer_id VARCHAR(50),
        customer_name VARCHAR(200),
        customer_email VARCHAR(255),
        customer_phone VARCHAR(50),
        customer_nationality VARCHAR(100),
        tour_name VARCHAR(200),
        tour_description TEXT,
        duration VARCHAR(50),
        tour_date DATE,
        guests INT DEFAULT 1,
        price_per_person DECIMAL(10,2),
        subtotal DECIMAL(10,2),
        tax_rate DECIMAL(10,2),
        tax_amount DECIMAL(10,2),
        total DECIMAL(10,2),
        currency VARCHAR(10) DEFAULT 'USD',
        status VARCHAR(50) DEFAULT 'pending',
        valid_until DATE,
        notes TEXT,
        room_breakdown TEXT,
        hotel_name VARCHAR(255) DEFAULT '',
        inclusions TEXT,
        exclusions TEXT,
        child_ages VARCHAR(100) DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )",
    
    "CREATE TABLE IF NOT EXISTS invoices (
        id VARCHAR(50) PRIMARY KEY,
        quote_id VARCHAR(50),
        booking_id VARCHAR(50),
        customer_id VARCHAR(50),
        customer_name VARCHAR(200),
        customer_email VARCHAR(255),
        customer_phone VARCHAR(50),
        customer_nationality VARCHAR(100),
        tour_name VARCHAR(200),
        tour_description TEXT,
        duration VARCHAR(50),
        tour_date DATE,
        guests INT DEFAULT 1,
        price_per_person DECIMAL(10,2),
        subtotal DECIMAL(10,2),
        tax_rate DECIMAL(10,2),
        tax_amount DECIMAL(10,2),
        total DECIMAL(10,2),
        currency VARCHAR(10) DEFAULT 'USD',
        status VARCHAR(50) DEFAULT 'issued',
        issued_date DATE,
        due_date DATE,
        paid_amount DECIMAL(10,2) DEFAULT 0,
        balance DECIMAL(10,2),
        notes TEXT,
        room_breakdown TEXT,
        hotel_name VARCHAR(255) DEFAULT '',
        inclusions TEXT,
        exclusions TEXT,
        child_ages VARCHAR(100) DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )",
    
    "CREATE TABLE IF NOT EXISTS posters (
        id VARCHAR(50) PRIMARY KEY,
        title VARCHAR(255),
        validity_start DATE,
        validity_end DATE,
        image_url TEXT,
        status VARCHAR(50) DEFAULT 'active',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )",
    
    "CREATE TABLE IF NOT EXISTS password_vault (
        id VARCHAR(50) PRIMARY KEY,
        service VARCHAR(200),
        username VARCHAR(255),
        password VARCHAR(255),
        category VARCHAR(100),
        url VARCHAR(500),
        notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )",
    
    "CREATE TABLE IF NOT EXISTS tasks (
        id VARCHAR(50) PRIMARY KEY,
        title VARCHAR(255) NOT NULL,
        description TEXT,
        due_date DATE NOT NULL,
        status VARCHAR(50) DEFAULT 'pending',
        booking_id VARCHAR(50) NULL,
        assigned_to VARCHAR(50) NULL,
        created_by VARCHAR(255),
        created_by_name VARCHAR(255),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        FOREIGN KEY (booking_id) REFERENCES bookings(id) ON DELETE SET NULL
    )",
    
    // HRM tables
    "CREATE TABLE IF NOT EXISTS attendance (
        id INT AUTO_INCREMENT PRIMARY KEY,
        staff_id VARCHAR(50) NOT NULL,
        date DATE NOT NULL,
        check_in DATETIME,
        check_out DATETIME,
        status VARCHAR(20) DEFAULT 'present',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY unique_staff_date (staff_id, date)
    )",
    
    "CREATE TABLE IF NOT EXISTS leave_requests (
        id VARCHAR(50) PRIMARY KEY,
        staff_id VARCHAR(50) NOT NULL,
        staff_name VARCHAR(255) DEFAULT '',
        leave_type VARCHAR(50) NOT NULL,
        start_date DATE NOT NULL,
        end_date DATE NOT NULL,
        reason TEXT,
        status VARCHAR(20) DEFAULT 'pending',
        approved_by VARCHAR(255) DEFAULT NULL,
        approved_at DATETIME DEFAULT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )",
    
    "CREATE TABLE IF NOT EXISTS payroll_records (
        id VARCHAR(50) PRIMARY KEY,
        staff_id VARCHAR(50) NOT NULL,
        staff_name VARCHAR(255) DEFAULT '',
        month VARCHAR(7) NOT NULL,
        gross_salary DECIMAL(10,2),
        deductions DECIMAL(10,2),
        net_pay DECIMAL(10,2),
        notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY unique_staff_month (staff_id, month)
    )",
    "CREATE TABLE IF NOT EXISTS roles (
        id VARCHAR(50) PRIMARY KEY,
        name VARCHAR(100) NOT NULL,
        permissions TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )"
];

try {
    foreach ($tables as $sql) {
        $pdo->exec($sql);
    }
    
    // Insert default settings
    $stmt = $pdo->prepare("INSERT IGNORE INTO settings (id, company_name) VALUES (1, 'Tourluxia Safaris')");
    $stmt->execute();
    
    // Helper function to add a column if it doesn't exist
    function addColumnIfMissing($pdo, $table, $column, $definition) {
        // Try direct ALTER (supports IF NOT EXISTS on MySQL 5.6+ / MariaDB 10.0+)
        try {
            $pdo->exec("ALTER TABLE `$table` ADD COLUMN IF NOT EXISTS `$column` $definition");
        } catch (PDOException $e) {
            // If the server doesn't understand IF NOT EXISTS, check manually
            $result = $pdo->query("SHOW COLUMNS FROM `$table` LIKE '$column'");
            if ($result->rowCount() == 0) {
                $pdo->exec("ALTER TABLE `$table` ADD COLUMN `$column` $definition");
            }
        }
    }

    // Add password column if missing (for upgrades)
    addColumnIfMissing($pdo, 'staff', 'password', "VARCHAR(255) NULL DEFAULT NULL");
    // HRM: Add salary column to staff table
    addColumnIfMissing($pdo, 'staff', 'salary', "DECIMAL(10,2) DEFAULT 0");

    // Add currency columns if upgrading older installation
    addColumnIfMissing($pdo, 'bookings', 'currency', "VARCHAR(10) DEFAULT 'KES'");
    addColumnIfMissing($pdo, 'quotes', 'currency', "VARCHAR(10) DEFAULT 'KES'");
    addColumnIfMissing($pdo, 'invoices', 'currency', "VARCHAR(10) DEFAULT 'KES'");
    
    // Add room breakdown and child ages columns for upgrades
    addColumnIfMissing($pdo, 'bookings', 'child_ages', "VARCHAR(100) DEFAULT ''");
    addColumnIfMissing($pdo, 'quotes', 'room_breakdown', "TEXT");
    addColumnIfMissing($pdo, 'invoices', 'room_breakdown', "TEXT");
    
    // Add hotel, inclusions, exclusions columns for upgrades
    addColumnIfMissing($pdo, 'bookings', 'hotel_name', "VARCHAR(255) DEFAULT ''");
    addColumnIfMissing($pdo, 'bookings', 'inclusions', "TEXT");
    addColumnIfMissing($pdo, 'bookings', 'exclusions', "TEXT");
    addColumnIfMissing($pdo, 'quotes', 'hotel_name', "VARCHAR(255) DEFAULT ''");
    addColumnIfMissing($pdo, 'quotes', 'inclusions', "TEXT");
    addColumnIfMissing($pdo, 'quotes', 'exclusions', "TEXT");
    addColumnIfMissing($pdo, 'quotes', 'child_ages', "VARCHAR(100) DEFAULT ''");
    addColumnIfMissing($pdo, 'invoices', 'hotel_name', "VARCHAR(255) DEFAULT ''");
    addColumnIfMissing($pdo, 'invoices', 'inclusions', "TEXT");
    addColumnIfMissing($pdo, 'invoices', 'exclusions', "TEXT");
    addColumnIfMissing($pdo, 'invoices', 'child_ages', "VARCHAR(100) DEFAULT ''");
    
    // Add EmailJS / OTP columns to settings for upgrades
    addColumnIfMissing($pdo, 'settings', 'emailjs_public_key', "VARCHAR(255) DEFAULT ''");
    addColumnIfMissing($pdo, 'settings', 'emailjs_service_id', "VARCHAR(255) DEFAULT ''");
    addColumnIfMissing($pdo, 'settings', 'emailjs_template_id', "VARCHAR(255) DEFAULT ''");
    addColumnIfMissing($pdo, 'settings', 'otp_recipient_email', "VARCHAR(255) DEFAULT ''");
    
    // Add missing columns for payments table
    addColumnIfMissing($pdo, 'payments', 'notes', "TEXT");
    addColumnIfMissing($pdo, 'payments', 'recorded_by', "VARCHAR(255) DEFAULT ''");
    addColumnIfMissing($pdo, 'payments', 'recorded_by_name', "VARCHAR(255) DEFAULT ''");
    
    // Add missing created_by_name for bookings
    addColumnIfMissing($pdo, 'bookings', 'created_by_name', "VARCHAR(200) DEFAULT ''");
    
    // Add approved_by_name for booking_expenses
    addColumnIfMissing($pdo, 'booking_expenses', 'approved_by_name', "VARCHAR(200) DEFAULT ''");
    
    // Add requested_by_name for company_expenses if missing
    addColumnIfMissing($pdo, 'company_expenses', 'requested_by_name', "VARCHAR(200) DEFAULT ''");
    addColumnIfMissing($pdo, 'company_expenses', 'approved_by_name', "VARCHAR(200) DEFAULT ''");
    
    // Add created_by_name for quotes/invoices
    addColumnIfMissing($pdo, 'quotes', 'created_by_name', "VARCHAR(200) DEFAULT ''");
    addColumnIfMissing($pdo, 'invoices', 'created_by_name', "VARCHAR(200) DEFAULT ''");
    
    // Add type, adults, kids, created_by to invoices (required for full invoice storage)
    addColumnIfMissing($pdo, 'invoices', 'type', "VARCHAR(50) DEFAULT 'invoice'");
    addColumnIfMissing($pdo, 'invoices', 'adults', "INT DEFAULT 0");
    addColumnIfMissing($pdo, 'invoices', 'kids', "INT DEFAULT 0");
    addColumnIfMissing($pdo, 'invoices', 'created_by', "VARCHAR(50) DEFAULT ''");
    
    // Add type, created_by to quotes (required for full quote storage)
    addColumnIfMissing($pdo, 'quotes', 'type', "VARCHAR(50) DEFAULT 'quote'");
    addColumnIfMissing($pdo, 'quotes', 'adults', "INT DEFAULT 0");
    addColumnIfMissing($pdo, 'quotes', 'kids', "INT DEFAULT 0");
    addColumnIfMissing($pdo, 'quotes', 'created_by', "VARCHAR(50) DEFAULT ''");
    
    // Quote management columns (assignment, checklist, tracking)
    addColumnIfMissing($pdo, 'quotes', 'assigned_to', "VARCHAR(50) DEFAULT ''");
    addColumnIfMissing($pdo, 'quotes', 'assigned_to_name', "VARCHAR(200) DEFAULT ''");
    addColumnIfMissing($pdo, 'quotes', 'quote_sent', "TINYINT DEFAULT 0");
    addColumnIfMissing($pdo, 'quotes', 'follow_up_done', "TINYINT DEFAULT 0");
    addColumnIfMissing($pdo, 'quotes', 'follow_up_date', "DATE NULL");
    
    echo "Database initialized successfully! <br>";
    echo "Delete this file (init_db.php) now for security. <br>";
    echo "<a href='index.html'>Go to Dashboard</a>";
    
} catch(PDOException $e) {
    echo "Error: " . $e->getMessage();
}
?>