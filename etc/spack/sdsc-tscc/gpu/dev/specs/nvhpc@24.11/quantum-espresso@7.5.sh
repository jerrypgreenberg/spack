#!/usr/bin/env bash

#SBATCH --job-name=quantum-espresso@7.5
#SBATCH --account=use300
#SBATCH --reservation=spack_dev_gpu
#SBATCH --qos hotel-gpu
#SBATCH --partition=hotel-gpu
#SBATCH --gpus=1
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=8
#SBATCH --time=00:30:00
#SBATCH --output=%x.o%j.%N

declare -xr LOCAL_TIME="$(date +'%Y%m%dT%H%M%S%z')"
declare -xir UNIX_TIME="$(date +'%s')"

declare -xr SYSTEM_NAME='tscc'

declare -xr SPACK_VERSION='0.21.2'
declare -xr SPACK_INSTANCE_NAME='gpu'
declare -xr SPACK_INSTANCE_DIR=/cm/shared/apps/spack/0.21.2/gpu

declare -xr SLURM_JOB_SCRIPT="$(scontrol show job ${SLURM_JOB_ID} | awk -F= '/Command=/{print $2}')"
declare -xr SLURM_JOB_MD5SUM="$(md5sum ${SLURM_JOB_SCRIPT})"

declare -xr SCHEDULER_MODULE='slurm'

echo "${UNIX_TIME} ${SLURM_JOB_ID} ${SLURM_JOB_MD5SUM} ${SLURM_JOB_DEPENDENCY}" 
echo ""

cat "${SLURM_JOB_SCRIPT}"

module purge
module load "${SCHEDULER_MODULE}"
module list
. "${SPACK_INSTANCE_DIR}/share/spack/setup-env.sh"

# QE v6.7 does not concretize with a +scalapack dependency using 
# standard package available in spack v0.17.2? Fixed when updating to
# latest spack develop branch on 2022/03/11. Placed in sdsc spack 
# package repo. Then upgraded to QE v7.0 instead.

declare -xr SPACK_PACKAGE='quantum-espresso@7.5'
declare -xr SPACK_COMPILER='nvhpc@24.11'
declare -xr SPACK_VARIANTS='+cuda ~elpa +epw ~ipo +mpi ~openmp +patch ~qmcpack'
declare -xr SPACK_DEPENDENCIES="^openblas@0.3.24/$(spack find --format '{hash:7}' openblas@0.3.24 % ${SPACK_COMPILER} ~ilp64 threads=none) ^fftw@3.3.10/$(spack find --format '{hash:7}' fftw@3.3.10 % ${SPACK_COMPILER} ~mpi ~openmp)"
declare -xr SPACK_SPEC="${SPACK_PACKAGE} % ${SPACK_COMPILER} ${SPACK_VARIANTS} ldflags=-L/cm/shared/apps/spack/0.21.2/gpu/opt/spack/linux-rocky9-skylake_avx512/gcc-11.4.1/nvhpc-24.11-unheqvt5lqcia633oeda2h6wjwc3uerj/Linux_x86_64/24.11/math_libs/lib64 ${SPACK_DEPENDENCIES}"
echo ${SPACK_SPEC}

printenv

spack config get compilers
spack config get config  
spack config get mirrors
spack config get modules
spack config get packages
spack config get repos
spack config get upstreams

spack spec --long --namespaces --types "${SPACK_SPEC}"
if [[ "${?}" -ne 0 ]]; then
  echo 'ERROR: spack concretization failed.'
  exit 1
fi

export TMPDIR=/tmp
time -p spack install -v --jobs "${SLURM_CPUS_PER_TASK}" --fail-fast --yes-to-all "${SPACK_SPEC}" 
if [[ "${?}" -ne 0 ]]; then
  echo 'ERROR: spack install failed.'
  exit 1
fi

spack module lmod refresh --delete-tree -y

sbatch --dependency="afterok:${SLURM_JOB_ID}" 'lammps@20230802.sh'

sleep 20
