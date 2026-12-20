<?php

declare(strict_types=1);

namespace Warehouse;

use Warehouse\Contracts\Labeled;

use function Warehouse\format_weight;

/** The words class Ghost {} in a comment declare nothing. */
final class Shelf implements Labeled
{
    private const NOTE = 'class Phantom { public function no() {} }';

    public function __construct(private string $code)
    {
    }

    public function label(): string
    {
        $suffix = "{$this->code}";
        return strtoupper($this->code) . "-$suffix";
    }

    public static function parse(string $raw): ?self
    {
        $parts = array_map(function (string $part) {
            return trim($part);
        }, explode('-', $raw));
        return $parts[0] === '' ? null : new self($parts[0]);
    }

    function legacyCode(): string
    {
        return $this->code;
    }

    protected function audit(): void
    {
    }

    private function secret(): void
    {
    }

    public function list(): array
    {
        return [self::class, static::class];
    }
}
