# SPDX-License-Identifier: MIT
import datetime
import html
import inspect
import mimetypes
import os
import time
import zipfile
from typing import Any

import jinja2

import odxtools

from .database import Database
from .exceptions import OdxError, odxraise
from .odxlink import DocType, OdxDocFragment, OdxLinkRef
from .odxtypes import bool_to_odxstr
from .utils import is_short_name


def jinja2_odxraise_helper(msg: str) -> None:
    raise Exception(msg)


def _validate_pdx_member_name(member_name: str) -> str:
    if (not member_name or member_name in {".", ".."} or "/" in member_name or
            "\\" in member_name or ":" in member_name or
            any(ord(ch) < 0x20 or ord(ch) == 0x7f for ch in member_name)):
        raise OdxError(f"Invalid PDX archive member name {member_name!r}")

    return member_name


def _make_category_member_name(short_name: str, suffix: str) -> str:
    if not is_short_name(short_name):
        odxraise(f"Category SHORT-NAME {short_name!r} is not a valid ODX short name")

    _validate_pdx_member_name(short_name)
    return _validate_pdx_member_name(f"{short_name}{suffix}")


def _make_auxiliary_member_name(output_file_name: str) -> str:
    zf_name = output_file_name.replace("\\", "/").rsplit("/", 1)[-1]
    if ":" in zf_name:
        raise OdxError(f"Invalid PDX auxiliary member name {output_file_name!r}")

    return _validate_pdx_member_name(zf_name)


def make_xml_attrib(attrib_name: str, attrib_val: Any | None) -> str:
    if attrib_val is None:
        return ""

    return f' {attrib_name}="{html.escape(attrib_val)}"'


def make_bool_xml_attrib(attrib_name: str, attrib_val: bool | None) -> str:
    if attrib_val is None:
        return ""

    return make_xml_attrib(attrib_name, bool_to_odxstr(attrib_val))


def set_category_docfrag(jinja_vars: dict[str, Any], category_short_name: str,
                         category_type: str) -> str:
    jinja_vars["cur_docfrags"] = [OdxDocFragment(category_short_name, DocType(category_type))]

    return ""


def set_layer_docfrag(jinja_vars: dict[str, Any], layer_short_name: str | None) -> str:
    cur_docfrags = jinja_vars["cur_docfrags"]

    if layer_short_name is None:
        jinja_vars["cur_docfrags"] = cur_docfrags[:1]
        return ""

    if len(cur_docfrags) == 1:
        cur_docfrags.append(OdxDocFragment(layer_short_name, DocType.LAYER))
    else:
        cur_docfrags[1] = OdxDocFragment(layer_short_name, DocType.LAYER)

    return ""


def make_ref_attribs(jinja_vars: dict[str, Any], ref: OdxLinkRef) -> str:
    cur_docfrags = jinja_vars["cur_docfrags"]

    for ref_frag in ref.ref_docs:
        if ref_frag in cur_docfrags:
            return f"ID-REF=\"{ref.ref_id}\""

    docfrag = ref.ref_docs[-1]
    return f"ID-REF=\"{ref.ref_id}\" DOCREF=\"{docfrag.doc_name}\" DOCTYPE=\"{docfrag.doc_type.value}\""


__module_filename = inspect.getsourcefile(odxtools)
assert isinstance(__module_filename, str)
__templates_dir = os.path.sep.join([os.path.dirname(__module_filename), "templates"])


def write_pdx_file(
    output_file_name: str,
    database: Database,
    templates_dir: str = __templates_dir,
) -> bool:
    """
    Write an internalized database to a PDX file.
    """
    file_index = []
    with zipfile.ZipFile(output_file_name, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:

        # write all files in the templates directory
        for root, _, files in os.walk(templates_dir):
            for template_file_name in files:
                # we are not interested in the autosave garbage of
                # editors...
                if template_file_name.startswith("."):
                    continue
                elif template_file_name.startswith("#"):
                    continue
                elif template_file_name.endswith("~"):
                    continue
                elif template_file_name.endswith(".bak"):
                    continue
                elif template_file_name.endswith(".xml.jinja2"):
                    continue
                elif template_file_name.endswith(".odx-cs"):
                    # we don't copy the comparam subset files (they
                    # are written based on the database)
                    continue

                template_file_mime_type = None
                if template_file_name.endswith(".odx-cs"):
                    template_file_mime_type = "application/x-asam.odx.odx-cs"
                elif template_file_name.endswith(".odx-d"):
                    template_file_mime_type = "application/x-asam.odx.odx-d"

                guessed_mime_type, guessed_encoding = mimetypes.guess_type(template_file_name)
                if template_file_mime_type is None:
                    if guessed_mime_type is not None:
                        template_file_mime_type = guessed_mime_type
                    else:
                        template_file_mime_type = "application/octet-stream"

                in_path = [root]
                in_path.append(template_file_name)
                in_file_name = os.path.sep.join(in_path)

                template_file_name = _validate_pdx_member_name(template_file_name)
                template_file_stats = os.stat(in_file_name)
                template_file_cdate = datetime.datetime.fromtimestamp(template_file_stats.st_ctime)
                template_file_creation_date = template_file_cdate.strftime("%Y-%m-%dT%H:%M:%S")
                file_index.append(
                    (template_file_name, template_file_creation_date, template_file_mime_type))
                with zf.open(template_file_name, "w") as out_file:
                    with open(in_file_name, "rb") as in_file:
                        out_file.write(in_file.read())

        # write the auxiliary files
        for output_file_name, data_file in database.auxiliary_files.items():
            file_cdate = datetime.datetime.fromtimestamp(time.time())
            creation_date = file_cdate.strftime("%Y-%m-%dT%H:%M:%S")

            mime_type = None
            if output_file_name.endswith(".odx-cs"):
                mime_type = "application/x-asam.odx.odx-cs"
            elif output_file_name.endswith(".odx-d"):
                mime_type = "application/x-asam.odx.odx-d"

            guessed_mime_type, guessed_encoding = mimetypes.guess_type(output_file_name)
            if mime_type is None:
                if guessed_mime_type is not None:
                    mime_type = guessed_mime_type
                else:
                    mime_type = "application/octet-stream"

            zf_name = _make_auxiliary_member_name(output_file_name)
            with zf.open(zf_name, "w") as out_file:
                file_index.append((zf_name, creation_date, mime_type))
                out_file.write(data_file.read())

        jinja_env = jinja2.Environment(loader=jinja2.FileSystemLoader(templates_dir))
        jinja_env.globals["getattr"] = getattr
        jinja_env.globals["hasattr"] = hasattr
        jinja_env.globals["odxraise"] = jinja2_odxraise_helper
        jinja_env.globals["make_xml_attrib"] = make_xml_attrib
        jinja_env.globals["make_bool_xml_attrib"] = make_bool_xml_attrib

        jinja_vars: dict[str, Any] = {}
        jinja_vars["odxtools_version"] = odxtools.__version__
        jinja_vars["database"] = database

        jinja_env.globals["set_category_docfrag"] = lambda cname, ctype: set_category_docfrag(
            jinja_vars, cname, ctype)
        jinja_env.globals["set_layer_docfrag"] = lambda lname: set_layer_docfrag(jinja_vars, lname)
        jinja_env.globals["make_ref_attribs"] = lambda ref: make_ref_attribs(jinja_vars, ref)

        # write the flash description objects
        flash_tpl = jinja_env.get_template("flash.odx-f.xml.jinja2")
        for flash in database.flashs:
            zf_file_name = _make_category_member_name(flash.short_name, ".odx-f")
            zf_file_cdate = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
            zf_mime_type = "application/x-asam.odx.odx-f"

            jinja_vars["flash"] = flash

            file_index.append((zf_file_name, zf_file_cdate, zf_mime_type))

            zf.writestr(zf_file_name, flash_tpl.render(**jinja_vars))

            del jinja_vars["flash"]

        # write the actual diagnostic data.
        dlc_tpl = jinja_env.get_template("diag_layer_container.odx-d.xml.jinja2")
        for dlc in database.diag_layer_containers:
            jinja_vars["dlc"] = dlc

            file_name = _make_category_member_name(dlc.short_name, ".odx-d")
            file_cdate = datetime.datetime.now()
            creation_date = file_cdate.strftime("%Y-%m-%dT%H:%M:%S")
            mime_type = "application/x-asam.odx.odx-d"

            file_index.append((file_name, creation_date, mime_type))
            zf.writestr(file_name, dlc_tpl.render(**jinja_vars))
            del jinja_vars["dlc"]

        # write the multiple ECU jobs specs
        multiple_ecu_jobs_spec_tpl = jinja_env.get_template(
            "multiple-ecu-job-spec.odx-m.xml.jinja2")
        for multiple_ecu_job_spec in database.multiple_ecu_job_specs:
            zf_file_name = _make_category_member_name(multiple_ecu_job_spec.short_name, ".odx-m")
            zf_file_cdate = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
            zf_mime_type = "application/x-asam.odx.odx-m"

            jinja_vars["multiple_ecu_job_spec"] = multiple_ecu_job_spec

            file_index.append((zf_file_name, zf_file_cdate, zf_mime_type))

            zf.writestr(zf_file_name, multiple_ecu_jobs_spec_tpl.render(**jinja_vars))

            del jinja_vars["multiple_ecu_job_spec"]

        # write the communication parameter specs
        comparam_spec_tpl = jinja_env.get_template("comparam-spec.odx-c.xml.jinja2")
        for comparam_spec in database.comparam_specs:
            zf_file_name = _make_category_member_name(comparam_spec.short_name, ".odx-c")
            zf_file_cdate = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
            zf_mime_type = "application/x-asam.odx.odx-c"

            jinja_vars["comparam_spec"] = comparam_spec

            file_index.append((zf_file_name, zf_file_cdate, zf_mime_type))

            zf.writestr(zf_file_name, comparam_spec_tpl.render(**jinja_vars))

            del jinja_vars["comparam_spec"]

        # write the communication parameter subsets
        comparam_subset_tpl = jinja_env.get_template("comparam-subset.odx-cs.xml.jinja2")
        for comparam_subset in database.comparam_subsets:
            zf_file_name = _make_category_member_name(comparam_subset.short_name, ".odx-cs")
            zf_file_cdate = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
            zf_mime_type = "application/x-asam.odx.odx-cs"

            jinja_vars["comparam_subset"] = comparam_subset

            file_index.append((zf_file_name, zf_file_cdate, zf_mime_type))

            zf.writestr(zf_file_name, comparam_subset_tpl.render(**jinja_vars))

            del jinja_vars["comparam_subset"]

        # write the ECU-config objects
        ecu_config_tpl = jinja_env.get_template("ecu_config.odx-e.xml.jinja2")
        for ecu_config in database.ecu_configs:
            zf_file_name = _make_category_member_name(ecu_config.short_name, ".odx-e")
            zf_file_cdate = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
            zf_mime_type = "application/x-asam.odx.odx-e"

            jinja_vars["ecu_config"] = ecu_config

            file_index.append((zf_file_name, zf_file_cdate, zf_mime_type))

            zf.writestr(zf_file_name, ecu_config_tpl.render(**jinja_vars))

            del jinja_vars["ecu_config"]

        # write the vehicle info specification objects
        vehicle_info_spec_tpl = jinja_env.get_template("vehicle_info_spec.odx-v.xml.jinja2")
        for vehicle_info_spec in database.vehicle_info_specs:
            zf_file_name = _make_category_member_name(vehicle_info_spec.short_name, ".odx-v")
            zf_file_cdate = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
            zf_mime_type = "application/x-asam.odx.odx-v"

            jinja_vars["vehicle_info_spec"] = vehicle_info_spec

            file_index.append((zf_file_name, zf_file_cdate, zf_mime_type))

            zf.writestr(zf_file_name, vehicle_info_spec_tpl.render(**jinja_vars))

            del jinja_vars["vehicle_info_spec"]

        # write the function dictionary objects
        function_dictionary_tpl = jinja_env.get_template("function_dictionary.odx-fd.xml.jinja2")
        for function_dictionary in database.function_dictionaries:
            zf_file_name = _make_category_member_name(function_dictionary.short_name, ".odx-fd")
            zf_file_cdate = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
            zf_mime_type = "application/x-asam.odx.odx-fd"

            jinja_vars["function_dictionary"] = function_dictionary

            file_index.append((zf_file_name, zf_file_cdate, zf_mime_type))

            zf.writestr(zf_file_name, function_dictionary_tpl.render(**jinja_vars))

            del jinja_vars["function_dictionary"]

        # write the index.xml file
        jinja_vars["file_index"] = file_index
        index_tpl = jinja_env.get_template("index.xml.jinja2")
        text = index_tpl.render(**jinja_vars)
        zf.writestr("index.xml", text)

    return True
