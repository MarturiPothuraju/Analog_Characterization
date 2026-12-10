.PHONY: pvt_op_char pvt_dc_sweep


targets:
	@echo "pvt_op_char pvt_dc_sweep mc_mismatch"

pvt_op_char:
	rm -rf cace/netlist
	cace cace/simple_current_mirror.yaml --source schematic --parameter pvt_op_char --max-run 1 --run-path run_pvt_op_char 

pvt_dc_sweep:
	rm -rf cace/netlist
	cace cace/simple_current_mirror.yaml --source schematic --parameter pvt_dc_sweep --max-run 1 --run-path run_dc_sweep

mc_mismatch:
	rm -rf cace/netlist
	cace cace/simple_current_mirror.yaml --source schematic --parameter mc_mismatch --force --max-run 1 --run-path run_mc_NE --sequential
