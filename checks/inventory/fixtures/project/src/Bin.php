<?php

namespace Warehouse;

abstract class Bin
{
    abstract public function capacity(): int;

    public function isFull(int $items): bool
    {
        return $items >= $this->capacity();
    }
}

enum Status: string
{
    case Open = 'open';

    public function label(): string
    {
        return ucfirst($this->value);
    }
}

class ShelfMissing extends \RuntimeException
{
}
