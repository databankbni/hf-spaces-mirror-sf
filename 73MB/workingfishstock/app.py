import os
import subprocess
import chess
import chess.engine
import gradio as gr

# --- 1. Mount Manually Uploaded Stockfish Binary ---
def get_engine_path():
    """
    Points directly to the manually uploaded Linux Stockfish binary
    and ensures it has correct system execution permissions.
    """
    local_bin = os.path.abspath("./stockfish-ubuntu-x86-64-avx2")
    
    if os.path.exists(local_bin):
        try:
            os.chmod(local_bin, 0o755)
            print(f"[Engine Setup] Successfully located binary and assigned permissions at: {local_bin}")
            return local_bin
        except Exception as perm_err:
            print(f"[Engine Setup] Permission assignment failed: {perm_err}")
    else:
        print(f"[Engine Setup] ERROR: Binary not found at {local_bin}.")
        
    return "stockfish"

ENGINE_PATH = get_engine_path()

# --- 2. Position Analysis Routine ---
def analyze_position(fen: str, depth: int = 18, num_lines: int = 3):
    # Explicitly cast to integers to prevent python-chess type errors
    depth = int(depth)
    num_lines = int(num_lines)
    
    print(f"[API Request] FEN: '{fen}' | Depth: {depth} | Lines: {num_lines}")
    
    try:
        board = chess.Board(fen)
    except ValueError:
        print("[API Error] Invalid FEN layout provided.")
        return {"error": "The provided configuration string is not a valid chess FEN sequence."}

    engine = None
    try:
        # Initialize the UCI engine process
        engine = chess.engine.SimpleEngine.popen_uci(ENGINE_PATH)
        
        # Pass multipv directly inside the analysis pipeline settings
        analysis_data = engine.analyse(
            board, 
            chess.engine.Limit(depth=depth),
            multipv=num_lines
        )
        
        # If multipv=1, python-chess returns a single dict instead of a list. 
        # Normalize it to a list wrapper so our loop works uniformly.
        if isinstance(analysis_data, dict):
            analysis_data = [analysis_data]
            
        parsed_lines = []
        for index, variant in enumerate(analysis_data):
            score_node = variant.get("score").white()
            
            if score_node.is_mate():
                mate_target = score_node.mate()
                eval_string = f"M{mate_target}" if mate_target > 0 else f"-M{abs(mate_target)}"
            else:
                raw_score = score_node.score() / 100.0
                eval_string = f"+{raw_score:.2f}" if raw_score > 0 else f"{raw_score:.2f}"
            
            principal_variation = variant.get("pv", [])
            temp_board_state = board.copy()
            move_sequence_list = []
            
            for move in principal_variation[:6]:
                move_sequence_list.append(temp_board_state.san(move))
                temp_board_state.push(move)
                
            parsed_lines.append({
                "line_rank": index + 1,
                "evaluation": eval_string,
                "continuation": " ".join(move_sequence_list)
            })
            
        response_data = {"fen": fen, "top_lines": parsed_lines}
        print(f"[API Response Success] Top line evaluation: {parsed_lines[0]['evaluation'] if parsed_lines else 'N/A'}")
        return response_data
        
    except Exception as run_err:
        print(f"[API Exception] Runtime calculation exception: {str(run_err)}")
        return {"error": f"Runtime calculation exception: {str(run_err)}"}
    finally:
        # Safely shut down the Stockfish engine process to prevent memory leaks
        if engine is not None:
            try:
                engine.quit()
                print("[Engine Lifecycle] Process terminated successfully.")
            except Exception as shutdown_err:
                print(f"[Engine Lifecycle] Exception occurred during process termination: {shutdown_err}")

# --- 3. Gradio Interface Component using gr.Blocks ---
with gr.Blocks(title="⚡ Stockfish Engine API Space") as app_ui:
    gr.Markdown("# ⚡ Stockfish Engine API Space")
    gr.Markdown("Exposes fully scalable backend chess computation pipelines.")
    
    with gr.Row():
        fen_input = gr.Textbox(
            label="Target FEN String Position Layout", 
            value=chess.STARTING_FEN,
            lines=1
        )
    with gr.Row():
        depth_input = gr.Slider(
            minimum=1, 
            maximum=25, 
            step=1, 
            value=18, 
            label="Calculation Depth (Processing Limit)"
        )
        lines_input = gr.Slider(
            minimum=1, 
            maximum=5, 
            step=1, 
            value=3, 
            label="Number of Alternative Lines (MultiPV Multiplier)"
        )
        
    submit_btn = gr.Button("Analyze Position", variant="primary")
    json_output = gr.JSON(label="Structured Engine Tree Output JSON")
    
    # We bind the analyze_position function and explicitly name this API endpoint "predict"
    # This matches the "/predict" endpoint called in our frontend
    submit_btn.click(
        fn=analyze_position,
        inputs=[fen_input, depth_input, lines_input],
        outputs=json_output,
        api_name="predict"
    )

if __name__ == "__main__":
    # .queue() enables Gradio's queue system
    # default_concurrency_limit=2 limits active Stockfish runs to match your 2 vCPUs
    app_ui.queue(default_concurrency_limit=2).launch()