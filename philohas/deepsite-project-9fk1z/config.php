<?php
// Prevent any output before headers
ob_start();

// CORS headers for security
header('Content-Type: application/json');
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Methods: GET, POST, PUT, DELETE, OPTIONS');
header('Access-Control-Allow-Headers: Content-Type, X-Requested-With');

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit;
}

// Database configuration - HOSTNAIL CPANEL SETTINGS
// Replace 'yourusername' with your actual cPanel username
define('DB_HOST', 'localhost');
define('DB_USER', 'yourusername_tourluxi_admin');  // Example: johndoe_tourluxi_admin
define('DB_PASS', 'YourStrongPasswordHere');        // The password you created in cPanel
define('DB_NAME', 'yourusername_tourluxi_dashboard'); // Example: johndoe_tourluxi_dashboard

// Connect to database
try {
    $pdo = new PDO("mysql:host=" . DB_HOST . ";dbname=" . DB_NAME . ";charset=utf8mb4", DB_USER, DB_PASS);
    $pdo->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
    $pdo->setAttribute(PDO::ATTR_DEFAULT_FETCH_MODE, PDO::FETCH_ASSOC);
    $pdo->setAttribute(PDO::ATTR_EMULATE_PREPARES, false);
} catch(PDOException $e) {
    http_response_code(500);
    echo json_encode(['error' => 'Database connection failed. Please check config.php credentials.']);
    exit;
}

// Helper function to send JSON response
function jsonResponse($data, $code = 200) {
    http_response_code($code);
    echo json_encode($data, JSON_PRETTY_PRINT);
    exit;
}

// Helper to validate input
function sanitize($pdo, $input) {
    if (is_array($input)) {
        foreach ($input as $key => $value) {
            $input[$key] = sanitize($pdo, $value);
        }
        return $input;
    }
    if (is_null($input)) return '';
    if (is_bool($input)) return $input ? '1' : '0';
    if (!is_string($input)) $input = strval($input);
    return htmlspecialchars(strip_tags(trim($input)), ENT_QUOTES, 'UTF-8');
}
?>