<?php

namespace Warehouse;

if (!function_exists('Warehouse\format_weight')) {
    function format_weight(int $grams): string
    {
        return number_format($grams / 1000, 2) . ' kg';
    }
}
