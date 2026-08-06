<?php
require_once 'config.php';
set_time_limit(0);

header('Content-Type: text/html; charset=utf-8');
echo "<html><head><title>Tourluxia DB Final Cleanup</title>
<style>body{font-family:monospace;padding:20px;background:#f0f4e8;color:#333}
.ok{color:green}.bad{color:red}.info{color:#666}h1{border-bottom:3px solid #5c6b3e;padding-bottom:10px}</style>
</head><body>";
echo "<h1>🧹 Tourluxia DB Final Cleanup</h1>";
echo "<p>Removing every trace of <code>undefinednull</code> and <code>nullundefined</code> from all tables, including JSON fields.</p><hr>";

$patterns = ['undefinednull', 'nullundefined'];
$standalone = ['undefined', 'null', 'undefinednull', 'nullundefined', 'NaN'];

// Get all tables
$tablesStmt = $pdo->query("SHOW TABLES");
$tables = $tablesStmt->fetchAll(PDO::FETCH_COLUMN);

$totalCleaned = 0;

foreach ($tables as $table) {
    echo "<p class='info'>🗄️ Processing table <code>$table</code> …</p>";

    // Get all columns
    $columnsStmt = $pdo->query("SHOW COLUMNS FROM `$table`");
    $columns = $columnsStmt->fetchAll(PDO::FETCH_ASSOC);

    foreach ($columns as $col) {
        $colName = $col['Field'];
        $colType = strtolower($col['Type']);

        // Only text columns
        if (strpos($colType, 'text') === false &&
            strpos($colType, 'char') === false) continue;

        $tableCleaned = 0;

        // 1. Replace garbage patterns anywhere inside the value
        foreach ($patterns as $pattern) {
            $stmt = $pdo->prepare("UPDATE `$table` SET `$colName` = REPLACE(`$colName`, ?, '') WHERE `$colName` LIKE ?");
            $stmt->execute([$pattern, "%$pattern%"]);
            $affected = $stmt->rowCount();
            if ($affected > 0) {
                $tableCleaned += $affected;
                echo "<p class='bad'>✗ <code>$table.$colName</code>: Removed '<b>$pattern</b>' from $affected row(s)</p>";
            }
        }

        // 2. Replace standalone garbage with empty string (exact match)
        foreach ($standalone as $garbage) {
            $stmt = $pdo->prepare("UPDATE `$table` SET `$colName` = '' WHERE `$colName` = ?");
            $stmt->execute([$garbage]);
            $affected = $stmt->rowCount();
            if ($affected > 0) {
                $tableCleaned += $affected;
                echo "<p class='bad'>✗ <code>$table.$colName</code>: Replaced standalone '<b>$garbage</b>' in $affected row(s)</p>";
            }
        }

        // 3. Clean JSON fields (room_breakdown) - parse, clean strings, re-encode
        if ($colName === 'room_breakdown' || strpos($colName, 'json') !== false) {
            $rows = $pdo->query("SELECT id, `$colName` FROM `$table` WHERE `$colName` IS NOT NULL AND `$colName` != ''");
            while ($row = $rows->fetch(PDO::FETCH_ASSOC)) {
                $id = $row['id'];
                $val = $row[$colName];
                if ($val) {
                    $obj = json_decode($val, true);
                    if ($obj && is_array($obj)) {
                        $cleaned = array_walk_recursive($obj, function(&$item, $key) {
                            if (is_string($item)) {
                                $item = str_replace(['undefinednull','nullundefined'], '', $item);
                                $item = trim($item);
                                if (in_array(strtolower($item), ['undefined','null',''])){
                                    $item = '';
                                }
                            }
                        });
                        $newVal = json_encode($obj);
                        if ($newVal !== $val) {
                            $pdo->prepare("UPDATE `$table` SET `$colName` = ? WHERE id = ?")->execute([$newVal, $id]);
                            $tableCleaned++;
                        }
                    }
                }
            }
        }

        if ($tableCleaned > 0) {
            $totalCleaned += $tableCleaned;
            echo "<p class='ok'>✔ <b>$table.$colName</b>: $tableCleaned field(s) cleaned</p>";
        }
    }
    echo "<hr>";
}

echo "<h2>Summary</h2>";
if ($totalCleaned > 0) {
    echo "<p class='bad'><b>$totalCleaned</b> total field(s) cleaned.</p>";
} else {
    echo "<p class='ok'>✅ Database is already completely clean!</p>";
}
echo "<p class='ok'>✅ Database is now free of <code>undefinednull</code>. <a href='index.html'>Go to Dashboard</a></p>";
echo "<hr><p class='info' style='font-size:12px'>⚠ For security, delete this file (<code>clean_db_v2.php</code>) after running it.</p>";
echo "</body></html>";