use std::io::{self, Read};

use apie_optimizer::{OrderCompilerInput, compile_level0_orders};

fn main() {
    let mut buffer = String::new();
    io::stdin()
        .read_to_string(&mut buffer)
        .expect("stdin should be readable");

    let input: OrderCompilerInput =
        serde_json::from_str(&buffer).expect("valid optimizer JSON input");
    let output = compile_level0_orders(input);
    println!(
        "{}",
        serde_json::to_string(&output).expect("valid optimizer JSON output")
    );
}
