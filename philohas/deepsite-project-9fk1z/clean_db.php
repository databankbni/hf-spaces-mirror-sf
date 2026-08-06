<?php
/**
 * Database Cleanup Script — removes all "undefinednull" garbage strings
 * Run this ONCE, then delete the file for security.
 */
require_once 'config.php';

header('Content-Type: text/html; charset=utf-8');

echo "<html><head><title>Tourluxia DB Cleanup</title>
<style>body{font-family:monospace;padding:20px;background:#f0f4e8;color:#333}
.ok{color:green}.bad{color:red}.info{color:#666}h1{border-bottom:3px solid #5c6b3e;padding-bottom:10px}</style>
</head><body>";
echo "<h1>🧹 Tourluxia Database Cleanup</h1>";
echo "<p>Scanning all tables for <code>undefinednull</code>, <code>nullundefined</code>, standalone <code>undefined</code>, and standalone <code>null</code> strings...</p><hr>";

// Patterns to clean — order matters (longest first)
$patterns = [
    'undefinednull',
    'nullundefined',
];

// Standalone garbage values (entire field value is exactly this)
$standalone = [
    'undefined',
    'null',
    'undefinednull',
    'nullundefined',
    'NaN',
];

$tables = [
    'bookings', 'tours', 'customers', 'staff', 'payments',
    'quotes', 'invoices', 'posters', 'password_vault',
    'company_expenses', 'booking_expenses', 'tasks', 'settings'
];

$totalCleaned = 0;
$totalTables = 0;

foreach ($tables as $table) {
    // Check if table exists
    try {
        $check = $pdo->query("SHOW TABLES LIKE '$table'");
        if ($check->rowCount() == 0) {
            echo "<p class='info'>⏭ Table <code>$table</code> does not exist — skipping</p>";
            continue;
        }
    } catch (PDOException $e) {
        echo "<p class='bad'>✗ Error checking table $table: " . $e->getMessage() . "</p>";
        continue;
    }

    // Get all text-type columns for this table
    try {
        $colStmt = $pdo->query("SHOW COLUMNS FROM `$table`");
        $columns = [];
        while ($col = $colStmt->fetch(PDO::FETCH_ASSOC)) {
            $type = strtolower($col['Type']);
            // Only scan string-type columns (varchar, text, char, etc.)
            if (strpos($type, 'varchar') !== false ||
                strpos($type, 'text') !== false ||
                strpos($type, 'char') !== false ||
                strpos($type, 'longtext') !== false ||
                strpos($type, 'mediumtext') !== false) {
                $columns[] = $col['Field'];
            }
        }
    } catch (PDOException $e) {
        echo "<p class='bad'>✗ Error reading columns from $table: " . $e->getMessage() . "</p>";
        continue;
    }

    if (empty($columns)) {
        echo "<p class='info'>⏭ Table <code>$table</code> has no text columns — skipping</p>";
        continue;
    }

    $tableCleaned = 0;

    foreach ($columns as $col) {
        // 1. Remove "undefinednull" / "nullundefined" patterns (can appear anywhere in string)
        foreach ($patterns as $pattern) {
            try {
                // Count matches first
                $countStmt = $pdo->prepare("SELECT COUNT(*) as cnt FROM `$table` WHERE `$col` LIKE ?");
                $countStmt->execute(["%$pattern%"]);
                $count = $countStmt->fetch()['cnt'];

                if ($count > 0) {
                    // Replace the pattern with empty string
                    $updateStmt = $pdo->prepare("UPDATE `$table` SET `$col` = REPLACE(`$col`, ?, '') WHERE `$col` LIKE ?");
                    $updateStmt->execute([$pattern, "%$pattern%"]);
                    $tableCleaned += $count;
                    echo "<p class='bad'>✗ <code>$table.$col</code>: Removed '<b>$pattern</b>' from <b>$count</b> row(s)</p>";
                }
            } catch (PDOException $e) {
                echo "<p class='bad'>✗ Error cleaning $table.$col for '$pattern': " . $e->getMessage() . "</p>";
            }
        }

        // 2. Replace standalone garbage values with empty string
        foreach ($standalone as $garbage) {
            try {
                $countStmt = $pdo->prepare("SELECT COUNT(*) as cnt FROM `$table` WHERE `$col` = ?");
                $countStmt->execute([$garbage]);
                $count = $countStmt->fetch()['cnt'];

                if ($count > 0) {
                    $updateStmt = $pdo->prepare("UPDATE `$table` SET `$col` = '' WHERE `$col` = ?");
                    $updateStmt->execute([$garbage]);
                    $tableCleaned += $count;
                    echo "<p class='bad'>✗ <code>$table.$col</code>: Replaced standalone '<b>$garbage</b>' in <b>$count</b> row(s)</p>";
                }
            } catch (PDOException $e) {
                echo "<p class='bad'>✗ Error cleaning $table.$col for standalone '$garbage': " . $e->getMessage() . "</p>";
            }
        }

        // 3. Trim leading/trailing whitespace
        try {
            $trimStmt = $pdo->prepare("UPDATE `$table` SET `$col` = TRIM(`$col`) WHERE `$col` != TRIM(`$col`) AND `$col` != ''");
            $trimStmt->execute();
            $trimmed = $trimStmt->rowCount();
            if ($trimmed > 0) {
                echo "<p class='info'>↔ <code>$table.$col</code>: Trimmed whitespace in <b>$trimmed</b> row(s)</p>";
            }
        } catch (PDOException $e) {
            // ignore trim errors
        }

        // 4. Convert empty strings in numeric columns that should be 0 (paid_amount, balance, total, etc.)
        $numericFields = ['paid_amount', 'balance', 'total', 'subtotal', 'tax_amount', 'amount', 
                          'total_price', 'package_cost', 'profit', 'price_per_person', 'tax_rate'];
        if (in_array($col, $numericFields)) {
            try {
                $zeroStmt = $pdo->prepare("UPDATE `$table` SET `$col` = '0' WHERE `$col` = '' OR `$col` IS NULL");
                $zeroStmt->execute();
                $zeroed = $zeroStmt->rowCount();
                if ($zeroed > 0) {
                    $tableCleaned += $zeroed;
                    echo "<p class='bad'>✗ <code>$table.$col</code>: Set <b>$zeroed</b> empty/null numeric fields to 0</p>";
                }
            } catch (PDOException $e) {
                // ignore
            }
        }
    }

    if ($tableCleaned > 0) {
        $totalTables++;
        echo "<p class='ok'>✔ <b>$table</b>: <b>$tableCleaned</b> field(s) cleaned</p>";
    } else {
        echo "<p class='ok'>✔ <b>$table</b>: Clean — no issues found</p>";
    }
    $totalCleaned += $tableCleaned;
    echo "<hr>";
}

echo "<h2>Summary</h2>";
if ($totalCleaned > 0) {
    echo "<p class='bad'><b>$totalCleaned</b> field(s) cleaned across <b>$totalTables</b> table(s).</p>";
    echo "<p class='ok'>✅ Database is now clean! <a href='index.html'>Go to Dashboard</a></p>";
} else {
    echo "<p class='ok'>✅ Database is already clean — no <code>undefinednull</code> found anywhere!</p>";
    echo "<p><a href='index.html'>Go to Dashboard</a></p>";
}

echo "<hr><p class='info' style='font-size:12px'>⚠ For security, delete this file (<code>clean_db.php</code>) after running it.</p>";
echo "</body></html>";
?>