<?php
// Lists the classes, traits, enums, interfaces and functions in PHP files read from STDIN, one path per
// line. PHP's own tokenizer reads each file, so no project code is loaded or executed.
declare(strict_types=1);

if (PHP_VERSION_ID < 80100 || !extension_loaded('tokenizer')) {
    fwrite(STDERR, "PHP 8.1 or later with the tokenizer extension is required\n");
    exit(2);
}

$found = [];
foreach (preg_split('/\R/', stream_get_contents(STDIN)) as $path) {
    if ($path === '') {
        continue;
    }
    $code = @file_get_contents($path);
    if ($code === false) {
        fwrite(STDERR, "Cannot read $path\n");
        exit(2);
    }
    try {
        // TOKEN_PARSE turns semi-reserved method names such as list() into T_STRING.
        $tokens = token_get_all($code, TOKEN_PARSE);
    } catch (ParseError $e) {
        fwrite(STDERR, sprintf("%s:%d: %s (PHP %s)\n", $path, $e->getLine(), $e->getMessage(), PHP_VERSION));
        exit(2);
    }
    array_push($found, ...declarations($tokens));
}
echo json_encode($found, JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR), "\n";

function declarations(array $all): array
{
    $noise = [T_WHITESPACE, T_COMMENT, T_DOC_COMMENT];
    $tokens = array_values(array_filter($all, fn ($t) => !is_array($t) || !in_array($t[0], $noise, true)));
    $kinds = [T_CLASS => 'class', T_INTERFACE => 'interface', T_TRAIT => 'trait'];
    if (defined('T_ENUM')) {
        $kinds[T_ENUM] = 'enum';
    }
    $hidden = [T_PRIVATE, T_PROTECTED];
    $modifiers = [T_PUBLIC, T_PROTECTED, T_PRIVATE, T_STATIC, T_ABSTRACT, T_FINAL];
    $id = fn ($t) => is_array($t) ? $t[0] : $t;

    $out = [];
    $stack = [];
    $pending = null;
    $namespace = '';
    $depth = 0;
    $parens = 0;
    $count = count($tokens);
    for ($i = 0; $i < $count; $i++) {
        $token = $id($tokens[$i]);
        if ($token === T_NAMESPACE) {
            $next = $tokens[$i + 1] ?? null;
            $namespace = is_array($next) && in_array($next[0], [T_STRING, T_NAME_QUALIFIED], true) ? $next[1] : '';
        } elseif (isset($kinds[$token]) && $id($tokens[$i - 1] ?? null) !== T_DOUBLE_COLON) {
            $next = $tokens[$i + 1] ?? null;
            // `new class (...) {...}` has no name and stays out of the list.
            $name = is_array($next) && $next[0] === T_STRING ? ltrim("$namespace\\$next[1]", '\\') : null;
            $pending = ['kind' => $kinds[$token], 'name' => $name, 'methods' => [], 'parens' => $parens];
        } elseif ($token === '(') {
            $parens++;
        } elseif ($token === ')') {
            $parens--;
        } elseif ($token === '{' || $token === T_CURLY_OPEN || $token === T_DOLLAR_OPEN_CURLY_BRACES) {
            $depth++;
            // A closure among an anonymous class's constructor arguments opens its brace first.
            if ($pending !== null && $token === '{' && $pending['parens'] === $parens) {
                $stack[] = $pending + ['depth' => $depth];
                $pending = null;
            }
        } elseif ($token === '}') {
            if ($stack && end($stack)['depth'] === $depth) {
                $done = array_pop($stack);
                if ($done['name'] !== null) {
                    $out[] = ['kind' => $done['kind'], 'name' => $done['name'], 'methods' => $done['methods']];
                }
            }
            $depth--;
        } elseif ($token === T_FUNCTION) {
            $at = $i + 1;
            if (in_array($id($tokens[$at] ?? null), ['&', T_AMPERSAND_NOT_FOLLOWED_BY_VAR_OR_VARARG], true)) {
                $at++;
            }
            // A declaration is a plain name followed by its parameters. This skips closures and
            // imports such as `use function Vendor\helper;`.
            if ($id($tokens[$at] ?? null) !== T_STRING || ($tokens[$at + 1] ?? null) !== '(') {
                continue;
            }
            $name = $tokens[$at][1];
            if (!$stack) {
                $out[] = ['kind' => 'function', 'name' => ltrim("$namespace\\$name", '\\'), 'methods' => []];
                continue;
            }
            $class = &$stack[count($stack) - 1];
            if ($class['depth'] !== $depth || $class['name'] === null) {
                unset($class);
                continue;
            }
            $visibility = [];
            for ($back = $i - 1; in_array($id($tokens[$back] ?? null), $modifiers, true); $back--) {
                $visibility[] = $id($tokens[$back]);
            }
            // Only methods with a body: abstract and interface methods end with a semicolon.
            $nested = 0;
            for ($ahead = $at + 1; $ahead < $count; $ahead++) {
                $next = $id($tokens[$ahead]);
                $nested += $next === '(' ? 1 : ($next === ')' ? -1 : 0);
                if ($nested === 0 && ($next === '{' || $next === ';')) {
                    break;
                }
            }
            if (!array_intersect($visibility, $hidden) && $id($tokens[$ahead] ?? null) === '{') {
                $class['methods'][] = $name;
            }
            unset($class);
        }
    }
    return $out;
}
