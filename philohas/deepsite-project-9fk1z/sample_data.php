<?php
// Run this file ONCE to populate sample data, then delete it.
require_once 'config.php';

try {
    // Insert a few staff members
    $staff = [
        ['STF-1', 'James', 'Kariuki', 'Tour Guide', 'james@example.com', '+254700111111', 'guide'],
        ['STF-2', 'Alice', 'Wanjiku', 'Office Manager', 'alice@example.com', '+254700222222', 'manager'],
    ];
    $stmt = $pdo->prepare("INSERT IGNORE INTO staff (id, first_name, last_name, role, email, phone, password) VALUES (?,?,?,?,?,?,?)");
    foreach ($staff as $s) {
        $stmt->execute([$s[0], $s[1], $s[2], $s[3], $s[4], $s[5], '']);
    }

    // Sample customers
    $customers = [
        ['CUST-1', 'John', 'Doe', 'john@example.com', '+254777000001', 'American'],
        ['CUST-2', 'Sarah', 'Smith', 'sarah@example.com', '+254777000002', 'British'],
    ];
    $stmt = $pdo->prepare("INSERT IGNORE INTO customers (id, first_name, last_name, email, phone, nationality) VALUES (?,?,?,?,?,?)");
    foreach ($customers as $c) {
        $stmt->execute([$c[0], $c[1], $c[2], $c[3], $c[4], $c[5]]);
    }

    // Sample bookings (one in USD, one in KES)
    $bookings = [
        ['BKG-1', 'CUST-1', 'John', 'Doe', 'John Doe', 'john@example.com', '+254777000001', null, 'Serengeti Safari', '3 days', '2025-04-01', '2025-04-03', 2, 0, 2, 2500.00, 1200.00, 'confirmed', 'KES'],
        ['BKG-2', 'CUST-2', 'Sarah', 'Smith', 'Sarah Smith', 'sarah@example.com', '+254777000002', null, 'Masai Mara Trip', '2 days', '2025-04-10', '2025-04-11', 1, 0, 1, 800.00, 400.00, 'pending', 'USD'],
    ];
    $stmt = $pdo->prepare("INSERT IGNORE INTO bookings (id, customer_id, first_name, last_name, customer_name, email, phone, tour_id, tour_name, duration, start_date, end_date, adults, kids, total_guests, total_price, package_cost, status, currency, created_by_name) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'Sample')");
    foreach ($bookings as $b) {
        $stmt->execute($b);
    }

    echo "Sample data inserted. Go to <a href='index.html'>Dashboard</a> and login.<br>";
    echo "Delete this file (sample_data.php) after testing!";
} catch (Exception $e) {
    echo "Error: " . $e->getMessage();
}