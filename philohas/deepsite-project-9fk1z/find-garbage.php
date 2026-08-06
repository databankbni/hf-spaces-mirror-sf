<?php
require_once 'config.php';

$tables = [
    'bookings', 'tours', 'customers', 'staff', 'payments',
    'quotes', 'invoices', 'posters', 'password_vault',
    'company_expenses', 'booking_expenses', 'tasks', 'settings'
];

echo "<h2>Remaining 'undefinednull' after cleanup</h2>";

foreach ($tables as $table) {
    $stmt = $pdo->query("SHOW TABLES LIKE '$table'");
    if ($stmt->rowCount() == 0) continue;

    $columns = $pdo->query("SHOW COLUMNS FROM `$table`");
    $textCols = [];
    while ($col = $columns->fetch(PDO::FETCH_ASSOC)) {
        $t = strtolower($col['Type']);
        if (strpos($t,'varchar')!==false || strpos($t,'text')!==false || strpos($t,'char')!==false) {
            $textCols[] = $col['Field'];
        }
    }

    foreach ($textCols as $col) {
        $stmt = $pdo->prepare("SELECT COUNT(*) as cnt FROM `$table` WHERE `$col` LIKE '%undefinednull%'");
        $stmt->execute();
        if ($stmt->fetch()['cnt'] > 0) {
            echo "<p>✗ <b>$table.$col</b> still contains 'undefinednull'</p>";
        }
    }
}

echo "<p>Scan complete. If nothing appears above, database is clean.</p>";