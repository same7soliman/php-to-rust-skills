use std::io::{self, Read};
use std::{env, process};

fn fail(code: i32, message: &str) -> ! {
    eprintln!("{message}");
    process::exit(code);
}

fn main() {
    let args: Vec<_> = env::args().skip(1).collect();
    if args.len() != 1
        || !(1..=3).contains(&args[0].len())
        || args[0].starts_with('0')
        || !args[0].bytes().all(|b| b.is_ascii_digit())
    {
        fail(2, "quantity must be 1 to 999 with no leading zeros");
    }
    let quantity: u32 = args[0].parse().unwrap();

    let mut input = String::new();
    if io::stdin().read_to_string(&mut input).is_err() {
        fail(3, "expected one item name");
    }
    let name = input
        .strip_suffix("\r\n")
        .or_else(|| input.strip_suffix('\n'))
        .unwrap_or(&input)
        .trim_matches(' ');
    if name.is_empty() || name.bytes().any(|b| b.is_ascii_control()) {
        fail(3, "expected one item name");
    }

    let total = quantity * if quantity >= 10 { 1000 } else { 1250 };
    println!("{quantity} x {name} = {total} cents");
}
