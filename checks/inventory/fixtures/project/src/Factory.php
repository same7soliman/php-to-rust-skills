<?php

namespace Warehouse;

class Factory
{
    public function make(): object
    {
        return new class (function () { return 1; }) {
            public function __construct(private \Closure $next)
            {
            }

            public function hidden(): int
            {
                return ($this->next)();
            }
        };
    }
}
