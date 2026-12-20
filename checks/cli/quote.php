<?php
declare(strict_types=1);

// One quantity in argv, one item name on stdin. All prices are in cents.
if ($argc !== 2 || !preg_match('/\A[1-9][0-9]{0,2}\z/', $argv[1])) {
    fwrite(STDERR, "quantity must be 1 to 999 with no leading zeros\n");
    exit(2);
}

$name = stream_get_contents(STDIN);
if (str_ends_with($name, "\n")) {
    $name = substr($name, 0, -1);
    if (str_ends_with($name, "\r")) {
        $name = substr($name, 0, -1);
    }
}
$name = trim($name, " ");
if ($name === '' || !preg_match('//u', $name) || preg_match('/[\x00-\x1f\x7f]/', $name)) {
    fwrite(STDERR, "expected one item name\n");
    exit(3);
}

$quantity = (int) $argv[1];
$total = $quantity * ($quantity >= 10 ? 1000 : 1250);
echo "$quantity x $name = $total cents\n";
