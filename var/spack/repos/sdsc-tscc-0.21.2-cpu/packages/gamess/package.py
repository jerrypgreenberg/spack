import os
from spack.package import *


class Gamess(MakefilePackage):
    """General Atomic and Molecular Electronic Structure System (GAMESS-US)."""

    homepage = "https://iastate.edu"
    manual_download = True

    version("2024.07", sha256="99051edec3cb8766822e1f77b7b41cf9f2d42ce61e66713e4b5125f7357cdea9")

    variant("mpi", default=True, description="Build with MPI instead of sockets")
    variant("openmp", default=False, description="Enable OpenMP threading support")

    depends_on("tcsh", type="build")
    depends_on("blas")
    depends_on("lapack")
    depends_on("openblas+ilp64", when="^openblas")
    depends_on("mpi", when="+mpi")

    # Apply your local rungms.patch located next to package.py
    patch("rungms.patch")

    parallel = False

    def url_for_version(self, version):
        return "file://{0}/gamess-{1}.tar.gz".format(os.getcwd(), version)

    def edit(self, spec, prefix):
        # 1. Compiler detection (GCC, Intel Classic, and Intel oneAPI)
        gfortran_ver = ""
        ifort_ver = ""

        if self.compiler.name == "gcc":
            fortran = "gfortran"
            gfortran_ver = f"{self.compiler.version[0]}.{self.compiler.version[1]}"
        elif self.compiler.name == "intel":
            fortran = "ifort"
            ifort_ver = str(self.compiler.version[0])
        elif self.compiler.name == "oneapi":
            fortran = "ifx"
            ifort_ver = str(self.compiler.version[0])
        else:
            raise InstallError(f"Unsupported compiler for GAMESS: {self.compiler.name}")

        # 2. Math library detection
        if "^openblas" in spec:
            mathlib = "openblas"
            mathpath = spec["blas"].prefix.lib
        elif "^intel-oneapi-mkl" in spec or "^intel-mkl" in spec:
            mathlib = "mkl"
            # Handle both oneAPI layout (<prefix>/mkl/latest/lib/intel64) and classic MKL
            mkl_root = spec["mkl"].prefix
            oneapi_mkl_lib = join_path(mkl_root, "mkl", "latest", "lib", "intel64")
            oneapi_mkl_lib_new = join_path(mkl_root, "mkl", "latest", "lib")
            if os.path.isdir(oneapi_mkl_lib):
                mathpath = oneapi_mkl_lib
            elif os.path.isdir(oneapi_mkl_lib_new):
                mathpath = oneapi_mkl_lib_new
            else:
                mathpath = spec["blas"].prefix.lib
        else:
            mathlib = "none"
            mathpath = ""

        # 3. MPI provider mapping to GAMESS DDI_MPI_CHOICE
        if "+mpi" in spec:
            comm = "mpi"
            mpi_name = spec["mpi"].name
            if mpi_name == "openmpi":
                mpilib = "openmpi"
            elif mpi_name in ("intel-oneapi-mpi", "intel-mpi"):
                mpilib = "impi"
            elif mpi_name == "mpich":
                mpilib = "mpich"
            elif mpi_name == "mvapich2":
                mpilib = "mvapich2"
            else:
                raise InstallError(f"Unsupported MPI provider for GAMESS: {mpi_name}")
            mpipath = spec["mpi"].prefix
        else:
            comm = "sockets"
            mpilib = ""
            mpipath = ""

        openmp_flag = "true" if "+openmp" in spec else "false"

        # 4. Generate install.info non-interactively
        install_info = f"""#!/bin/csh
setenv GMS_PATH            {self.stage.source_path}
setenv GMS_BUILD_DIR       {prefix}
setenv GMS_TARGET          linux64
setenv GMS_HPC_SYSTEM_TARGET ""
setenv GMS_VERSION         00
setenv GMS_FORTRAN         {fortran}
setenv GMS_GFORTRAN_VERNO  {gfortran_ver}
setenv GMS_IFORT_VERNO     {ifort_ver}
setenv GMS_DEBUG_FLAGS     "" 
setenv GMS_DEBUG_LINK_FLAGS ""
setenv GMS_FPE_FLAGS       ""
setenv GMS_EXTRA_OBJS      ""
setenv GMS_LIN_FLAGS       ""
setenv GMS_L64_OPT         ""
setenv GMS_INT_OPT         ""
setenv GMS_IPA_OPT         ""
setenv GMS_IPO_OPT         ""
setenv GMS_MATHLIB         {mathlib}
setenv GMS_MATHLIB_PATH    {mathpath}
setenv GMS_LAPACK_LINK_LINE ""
setenv GMS_THREADED_BLAS   false
setenv GMS_SCALAPACK       false
setenv GMS_DDI_COMM        {comm}
setenv DDI_MPI_CHOICE      {mpilib}
setenv DDI_MPI_ROOT        {mpipath}
setenv GMS_MPI_LIB         {mpilib}
setenv GMS_MPI_PATH        {mpipath}
setenv GMS_SHMTYPE         sysv
setenv GMS_OPENMP          {openmp_flag}
setenv GMS_OPENMP_OFFLOAD  false
setenv GMS_USE_HIPFORT     false
setenv GMS_PHI             none
setenv GMS_LIBXC           false
setenv GMS_MDI             false
setenv GMS_MSUAUTO         false
setenv GMS_HPCCHEM         false
setenv GMS_HPCCHEM_CUDA    false
setenv GMS_HPCCHEM_MAGMA   false
setenv GMS_HPCCHEM_USE_DATA_SERVERS false
setenv GMS_LIBCCHEM        false
setenv GMS_VM2             false
setenv TINKER              false
setenv VB2000              false
setenv XMVB                false
setenv NEO                 false
setenv NBO                 false
setenv RISM                false
"""
        with open("install.info", "w") as f:
            f.write(install_info)

        filter_file(
            r"set GMSPATH=~/gamess",
            f"set GMSPATH={prefix}",
            "rungms",
        )
        mpitype=self.spec["mpi"].name
        if mpitype == 'intel-mpi' or mpitype == 'intel-oneapi-mpi':
            mpitype='impi'
        filter_file(
            r"set DDI_MPI_CHOICE=.*",
            f"set DDI_MPI_CHOICE={mpitype}",
            "rungms",
        )

        # 5. Patch lked for OpenBLAS ILP64 (libopenblas64_.a and _64_ symbol aliases)
        if "^openblas" in spec:
            filter_file(
                r"libopenblas64\.a",
                "libopenblas64_.a",
                "lked",
            )

            openblas = self.spec["openblas"]
            if openblas.satisfies("+ilp64 symbol_suffix=64_"):
                import subprocess
                lib_path = join_path(openblas.prefix.lib, "libopenblas64_.a")
                nm_out = subprocess.check_output(["nm", "-g", "--defined-only", lib_path], text=True)

                syms = set()
                for line in nm_out.splitlines():
                    parts = line.split()
                    if len(parts) == 3 and parts[1] in ("T", "W"):
                        sym = parts[2]
                        if sym.endswith("_64_"):
                            syms.add(sym[:-3])  # e.g., dgemm_64_ -> dgemm_

                defsym_file = join_path(self.stage.source_path, "openblas64_aliases.ld")
                with open(defsym_file, "w") as f:
                    for sym in sorted(syms):
                        f.write(f"EXTERN({sym}64_)\n")
                        f.write(f"PROVIDE({sym} = {sym}64_);\n")

                # Inject the linker script only on the set openblaslib= line in lked
                filter_file(
                    r"set openblaslib=\$GMS_MATHLIB_PATH/libopenblas64_\.a",
                    f'set openblaslib="$GMS_MATHLIB_PATH/libopenblas64_.a {defsym_file}"',
                    "lked",
                )

        if "+mpi" in spec:
            filter_file(
                r"set DDI_MPI_CHOICE=.*",
                f"set DDI_MPI_CHOICE={mpilib}",
                "rungms",
            )

    def build(self, spec, prefix):
        mkdirp(prefix)
        mkdirp(join_path(prefix, "ddi"))
        mkdirp(join_path(prefix, "object"))
        make("ddi")
        make("modules")
        make()

    def install(self, spec, prefix):
        copy(join_path(os.path.dirname(self.module.__file__),'generate_pbs_nodefile'),prefix.g16)
        install_tree("auxdata", join_path(prefix, "auxdata"))
        install_tree("tools", join_path(prefix, "tools"))
        install("rungms", prefix)
        install("gms-files.csh", prefix)

    def setup_run_environment(self, env):
        env.prepend_path("PATH", self.prefix)
