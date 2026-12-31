# SPDX-License-Identifier: MIT
import inspect
import os
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

import jinja2
from packaging.version import Version

import odxtools
from odxtools.compumethods.compucategory import CompuCategory
from odxtools.compumethods.compucodecompumethod import CompuCodeCompuMethod
from odxtools.compumethods.compuconst import CompuConst
from odxtools.compumethods.compudefaultvalue import CompuDefaultValue
from odxtools.compumethods.compuinternaltophys import CompuInternalToPhys
from odxtools.compumethods.compuphystointernal import CompuPhysToInternal
from odxtools.compumethods.compurationalcoeffs import CompuRationalCoeffs
from odxtools.compumethods.compuscale import CompuScale
from odxtools.compumethods.createanycompumethod import create_any_compu_method_from_et
from odxtools.compumethods.intervaltype import IntervalType
from odxtools.compumethods.limit import Limit
from odxtools.compumethods.linearcompumethod import LinearCompuMethod
from odxtools.compumethods.ratfunccompumethod import RatFuncCompuMethod
from odxtools.compumethods.scalelinearcompumethod import ScaleLinearCompuMethod
from odxtools.compumethods.scaleratfunccompumethod import ScaleRatFuncCompuMethod
from odxtools.compumethods.tabintpcompumethod import TabIntpCompuMethod
from odxtools.compumethods.texttablecompumethod import TexttableCompuMethod
from odxtools.exceptions import DecodeError, EncodeError, OdxError
from odxtools.odxdoccontext import OdxDocContext
from odxtools.odxlink import DocType, OdxDocFragment
from odxtools.odxtypes import DataType
from odxtools.progcode import ProgCode
from odxtools.writepdxfile import jinja2_odxraise_helper, make_bool_xml_attrib, make_xml_attrib

doc_frags = (OdxDocFragment("UnitTest", DocType.CONTAINER),)


class TestLinearCompuMethod(unittest.TestCase):

    def setUp(self) -> None:
        """Prepares the jinja environment and the sample linear compumethod"""

        def _get_jinja_environment() -> jinja2.environment.Environment:
            __module_filename = inspect.getsourcefile(odxtools)
            assert isinstance(__module_filename, str)
            templates_dir = os.path.sep.join([os.path.dirname(__module_filename), "templates"])

            jinja_env = jinja2.Environment(loader=jinja2.FileSystemLoader(templates_dir))

            jinja_env.globals["getattr"] = getattr
            jinja_env.globals["hasattr"] = hasattr
            jinja_env.globals["odxraise"] = jinja2_odxraise_helper
            jinja_env.globals["make_xml_attrib"] = make_xml_attrib
            jinja_env.globals["make_bool_xml_attrib"] = make_bool_xml_attrib

            return jinja_env

        self.jinja_env = _get_jinja_environment()

        self.linear_compumethod = LinearCompuMethod(
            category=CompuCategory.LINEAR,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_INT32,
                        numerators=[0, 1],
                        denominators=[3600],
                    ),
                    domain_type=DataType.A_INT32,
                    range_type=DataType.A_INT32),
            ]),
            internal_type=DataType.A_INT32,
            physical_type=DataType.A_INT32,
        )

        self.linear_compumethod_xml = f"""
        <COMPU-METHOD>
            <CATEGORY>LINEAR</CATEGORY>
            <COMPU-INTERNAL-TO-PHYS>
                <COMPU-SCALES>
                    <COMPU-SCALE>
                        <COMPU-RATIONAL-COEFFS>
                            <COMPU-NUMERATOR>
                                <V>{self.linear_compumethod.segment.offset}</V>
                                <V>{self.linear_compumethod.segment.factor}</V>
                            </COMPU-NUMERATOR>
                            <COMPU-DENOMINATOR>
                                <V>{self.linear_compumethod.segment.denominator}</V>
                            </COMPU-DENOMINATOR>
                        </COMPU-RATIONAL-COEFFS>
                    </COMPU-SCALE>
                </COMPU-SCALES>
            </COMPU-INTERNAL-TO-PHYS>
        </COMPU-METHOD>
        """

    def test_read_odx(self) -> None:
        """Test parsing of linear compumethod"""
        expected = self.linear_compumethod

        et_element = ElementTree.fromstring(self.linear_compumethod_xml)
        actual = create_any_compu_method_from_et(
            et_element,
            OdxDocContext(Version("2.2.0"), doc_frags),
            internal_type=expected.internal_type,
            physical_type=expected.physical_type)
        self.assertIsInstance(actual, LinearCompuMethod)
        assert isinstance(actual, LinearCompuMethod)
        self.assertEqual(expected.physical_type, actual.physical_type)
        self.assertEqual(expected.internal_type, actual.internal_type)
        self.assertEqual(expected.segment.offset, actual.segment.offset)
        self.assertEqual(expected.segment.factor, actual.segment.factor)
        self.assertEqual(expected.segment.denominator, actual.segment.denominator)

    def test_write_odx(self) -> None:
        self.maxDiff = None
        dlc_tpl = self.jinja_env.get_template("macros/printCompuMethod.xml.jinja2")
        module = dlc_tpl.make_module()

        actual_xml = module.printCompuMethod(self.linear_compumethod)  # type: ignore[attr-defined]

        expected_xml = self.linear_compumethod_xml

        # We ignore spaces
        def remove_spaces(string: str) -> str:
            return "".join(string.split())

        self.assertEqual(remove_spaces(actual_xml), remove_spaces(expected_xml))

    def test_read_odx_fractional_coefficients(self) -> None:
        """The coefficients may be fractional even if the physical type is an integer"""
        et_element = ElementTree.fromstring("""
          <COMPU-METHOD>
            <CATEGORY>LINEAR</CATEGORY>
            <COMPU-INTERNAL-TO-PHYS>
              <COMPU-SCALES>
                <COMPU-SCALE>
                  <COMPU-RATIONAL-COEFFS>
                    <COMPU-NUMERATOR>
                      <V>1</V>
                      <V>0.4</V>
                    </COMPU-NUMERATOR>
                    <COMPU-DENOMINATOR>
                      <V>0.5</V>
                    </COMPU-DENOMINATOR>
                  </COMPU-RATIONAL-COEFFS>
                </COMPU-SCALE>
              </COMPU-SCALES>
            </COMPU-INTERNAL-TO-PHYS>
          </COMPU-METHOD>
        """)

        for physical_type in (DataType.A_INT32, DataType.A_UINT32):
            with self.subTest(physical_type=physical_type):
                compu_method = create_any_compu_method_from_et(
                    et_element,
                    OdxDocContext(Version("2.2.0"), doc_frags),
                    internal_type=DataType.A_UINT32,
                    physical_type=physical_type)
                assert isinstance(compu_method, LinearCompuMethod)

                self.assertEqual(compu_method.segment.offset, 1)
                self.assertIsInstance(compu_method.segment.offset, int)
                self.assertEqual(compu_method.segment.factor, 0.4)
                self.assertEqual(compu_method.segment.denominator, 0.5)

                # (1 + 0.4*5)/0.5 = 6 and (1 + 0.4*9)/0.5 = 9.2
                self.assertEqual(compu_method.convert_internal_to_physical(5), 6)
                self.assertEqual(compu_method.convert_internal_to_physical(9), 9)
                self.assertEqual(compu_method.convert_physical_to_internal(6), 5)

    def test_read_odx_hexadecimal_coefficients(self) -> None:
        """Integer coefficients may be specified as hexadecimal numbers"""
        et_element = ElementTree.fromstring("""
          <COMPU-RATIONAL-COEFFS>
            <COMPU-NUMERATOR>
              <V>-0x10</V>
              <V>0x1E3</V>
            </COMPU-NUMERATOR>
            <COMPU-DENOMINATOR>
              <V>0x2</V>
            </COMPU-DENOMINATOR>
          </COMPU-RATIONAL-COEFFS>
        """)

        coeffs = CompuRationalCoeffs.coeffs_from_et(
            et_element, OdxDocContext(Version("2.2.0"), doc_frags), value_type=DataType.A_INT32)

        self.assertEqual(coeffs.numerators, [-16, 483])
        self.assertEqual(coeffs.denominators, [2])

    def test_read_odx_non_finite_coefficients(self) -> None:
        """Infinity and NaN are not valid as coefficients of integer types"""
        for value in ("inf", "-inf", "nan"):
            with self.subTest(value=value):
                et_element = ElementTree.fromstring(f"""
                  <COMPU-RATIONAL-COEFFS>
                    <COMPU-NUMERATOR>
                      <V>{value}</V>
                    </COMPU-NUMERATOR>
                  </COMPU-RATIONAL-COEFFS>
                """)

                with self.assertRaises(OdxError):
                    CompuRationalCoeffs.coeffs_from_et(
                        et_element,
                        OdxDocContext(Version("2.2.0"), doc_frags),
                        value_type=DataType.A_INT32)

    def test_linear_compu_method_type_denom_not_one(self) -> None:
        compu_method = LinearCompuMethod(
            category=CompuCategory.LINEAR,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    lower_limit=Limit(
                        value_raw="0",
                        value_type=DataType.A_INT32,
                        interval_type=IntervalType.INFINITE),
                    upper_limit=Limit(
                        value_raw="0",
                        value_type=DataType.A_INT32,
                        interval_type=IntervalType.INFINITE),
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_INT32,
                        numerators=[0, 1],
                        denominators=[3600],
                    ),
                    domain_type=DataType.A_INT32,
                    range_type=DataType.A_INT32),
            ]),
            internal_type=DataType.A_INT32,
            physical_type=DataType.A_INT32)

        self.assertEqual(compu_method.convert_physical_to_internal(2), 7200)
        self.assertEqual(compu_method.convert_internal_to_physical(7200), 2)

    def test_linear_compu_method_type_int_int(self) -> None:
        compu_method = LinearCompuMethod(
            category=CompuCategory.LINEAR,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_INT32,
                        numerators=[1, 3],
                        denominators=[1],
                    ),
                    domain_type=DataType.A_INT32,
                    range_type=DataType.A_INT32),
            ]),
            internal_type=DataType.A_INT32,
            physical_type=DataType.A_INT32)

        self.assertEqual(compu_method.convert_internal_to_physical(4), 13)
        self.assertEqual(compu_method.convert_internal_to_physical(0), 1)
        self.assertEqual(compu_method.convert_internal_to_physical(-2), -5)

        self.assertEqual(compu_method.convert_physical_to_internal(13), 4)
        self.assertEqual(compu_method.convert_physical_to_internal(1), 0)
        self.assertEqual(compu_method.convert_physical_to_internal(-5), -2)

    def test_linear_compu_method_type_int_float(self) -> None:
        compu_method = LinearCompuMethod(
            category=CompuCategory.LINEAR,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_INT32,
                        numerators=[1, 3],
                        denominators=[1],
                    ),
                    domain_type=DataType.A_INT32,
                    range_type=DataType.A_FLOAT32),
            ]),
            internal_type=DataType.A_INT32,
            physical_type=DataType.A_FLOAT32)

        self.assertTrue(compu_method.is_valid_internal_value(123))
        self.assertFalse(compu_method.is_valid_internal_value("123"))
        self.assertFalse(compu_method.is_valid_internal_value(1.2345))

        self.assertTrue(compu_method.is_valid_physical_value(1.2345))
        self.assertTrue(compu_method.is_valid_physical_value(123))
        self.assertFalse(compu_method.is_valid_physical_value("123"))

    def test_linear_compu_method_type_float_int(self) -> None:
        compu_method = LinearCompuMethod(
            category=CompuCategory.LINEAR,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_INT32,
                        numerators=[1, 3],
                        denominators=[1],
                    ),
                    domain_type=DataType.A_INT32,
                    range_type=DataType.A_INT32),
            ]),
            internal_type=DataType.A_FLOAT32,
            physical_type=DataType.A_INT32)
        self.assertTrue(compu_method.is_valid_internal_value(1.2345))
        self.assertTrue(compu_method.is_valid_internal_value(123))
        self.assertFalse(compu_method.is_valid_internal_value("123"))

        self.assertTrue(compu_method.is_valid_physical_value(123))
        self.assertFalse(compu_method.is_valid_physical_value("123"))
        self.assertFalse(compu_method.is_valid_physical_value(1.2345))

    def test_linear_compu_method_type_string(self) -> None:
        with self.assertRaises(OdxError):
            LinearCompuMethod(
                category=CompuCategory.LINEAR,
                compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                    CompuScale(
                        compu_rational_coeffs=CompuRationalCoeffs(
                            value_type=DataType.A_INT32,
                            numerators=[1, 3],
                            denominators=[1],
                        ),
                        domain_type=DataType.A_INT32,
                        range_type=DataType.A_INT32),
                ]),
                internal_type=DataType.A_ASCIISTRING,
                physical_type=DataType.A_UNICODE2STRING)

    def test_linear_compu_method_limits(self) -> None:
        compu_method = LinearCompuMethod(
            category=CompuCategory.LINEAR,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    lower_limit=Limit(value_raw="2", value_type=DataType.A_INT32),
                    upper_limit=Limit(value_raw="15", value_type=DataType.A_INT32),
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_INT32,
                        numerators=[1, 5],
                        denominators=[1],
                    ),
                    domain_type=DataType.A_INT32,
                    range_type=DataType.A_INT32),
            ]),
            internal_type=DataType.A_INT32,
            physical_type=DataType.A_INT32)

        self.assertFalse(compu_method.is_valid_internal_value(-3))
        self.assertFalse(compu_method.is_valid_internal_value(1))
        self.assertFalse(compu_method.is_valid_internal_value(16))

        self.assertTrue(compu_method.is_valid_internal_value(2))
        self.assertTrue(compu_method.is_valid_internal_value(15))
        self.assertTrue(compu_method.is_valid_internal_value(7))

        self.assertFalse(compu_method.is_valid_physical_value(10))
        self.assertFalse(compu_method.is_valid_physical_value(77))

        self.assertTrue(compu_method.is_valid_physical_value(11))
        self.assertTrue(compu_method.is_valid_physical_value(21))
        self.assertTrue(compu_method.is_valid_physical_value(76))

        self.assertEqual(compu_method.convert_internal_to_physical(4), 21)
        self.assertEqual(compu_method.convert_physical_to_internal(21), 4)

    def test_linear_compu_method_physical_limits(self) -> None:
        # Define decoding function: f: (2, 15] -> [-74, -14], f(x) = -5*x + 1
        compu_method = LinearCompuMethod(
            category=CompuCategory.LINEAR,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    lower_limit=Limit(
                        value_raw="2", value_type=DataType.A_INT32,
                        interval_type=IntervalType.OPEN),
                    upper_limit=Limit(value_raw="15", value_type=DataType.A_INT32),
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_INT32,
                        numerators=[1, -5],
                        denominators=[1],
                    ),
                    domain_type=DataType.A_INT32,
                    range_type=DataType.A_INT32),
            ]),
            internal_type=DataType.A_INT32,
            physical_type=DataType.A_INT32)

        assert compu_method.segment.internal_lower_limit is not None
        assert compu_method.segment.internal_upper_limit is not None
        assert compu_method.segment.physical_lower_limit is not None
        assert compu_method.segment.physical_upper_limit is not None

        self.assertEqual(
            compu_method.segment.internal_lower_limit,
            Limit(value_raw="2", value_type=DataType.A_INT32, interval_type=IntervalType.OPEN))
        self.assertEqual(compu_method.segment.internal_upper_limit,
                         Limit(value_raw="15", value_type=DataType.A_INT32))
        self.assertEqual(compu_method.segment.internal_upper_limit.interval_type, None)

        self.assertEqual(compu_method.segment.physical_lower_limit,
                         Limit(value_raw="-74", value_type=DataType.A_INT32))
        self.assertEqual(
            compu_method.segment.physical_upper_limit,
            Limit(value_raw="-9", value_type=DataType.A_INT32, interval_type=IntervalType.OPEN))

        self.assertFalse(compu_method.segment.internal_lower_limit.complies_to_lower(2))
        self.assertTrue(compu_method.segment.internal_lower_limit.complies_to_lower(3))
        self.assertTrue(compu_method.segment.internal_upper_limit.complies_to_upper(15))
        self.assertFalse(compu_method.segment.internal_upper_limit.complies_to_upper(16))

        self.assertFalse(compu_method.segment.physical_lower_limit.complies_to_lower(-75))
        self.assertTrue(compu_method.segment.physical_lower_limit.complies_to_lower(-74))
        self.assertTrue(compu_method.segment.physical_upper_limit.complies_to_upper(-10))
        self.assertFalse(compu_method.segment.physical_upper_limit.complies_to_upper(-9))

        self.assertTrue(compu_method.is_valid_internal_value(3))
        self.assertTrue(compu_method.is_valid_internal_value(15))
        self.assertFalse(compu_method.is_valid_internal_value(2))
        self.assertFalse(compu_method.is_valid_internal_value(16))

        self.assertFalse(compu_method.is_valid_physical_value(-75))
        self.assertTrue(compu_method.is_valid_physical_value(-74))
        self.assertTrue(compu_method.is_valid_physical_value(-14))
        self.assertTrue(compu_method.is_valid_physical_value(-10))
        self.assertFalse(compu_method.is_valid_physical_value(-9))

    def test_linear_compu_method_physical_limits_rounding(self) -> None:

        def create_compu_method(numerators: list[float],
                                lower: str,
                                upper: str,
                                interval_type: IntervalType | None = None) -> LinearCompuMethod:
            return LinearCompuMethod(
                category=CompuCategory.LINEAR,
                compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                    CompuScale(
                        lower_limit=Limit(
                            value_raw=lower,
                            value_type=DataType.A_UINT32,
                            interval_type=interval_type),
                        upper_limit=Limit(
                            value_raw=upper,
                            value_type=DataType.A_UINT32,
                            interval_type=interval_type),
                        compu_rational_coeffs=CompuRationalCoeffs(
                            value_type=DataType.A_FLOAT64,
                            numerators=numerators,
                            denominators=[1],
                        ),
                        domain_type=DataType.A_UINT32,
                        range_type=DataType.A_FLOAT64),
                ]),
                internal_type=DataType.A_UINT32,
                physical_type=DataType.A_FLOAT64)

        # f: [7, 160] -> [0.7, 16], f(x) = 0.1*x. In floating point,
        # 0.1*7 is 0.7000000000000001, i.e., slightly larger than 0.7
        compu_method = create_compu_method([0, 0.1], "7", "160")
        self.assertTrue(compu_method.is_valid_physical_value(0.7))
        self.assertEqual(compu_method.convert_physical_to_internal(0.7), 7)
        self.assertFalse(compu_method.is_valid_physical_value(0.6999999999))

        # f: [0, 3] -> [0, 0.9], f(x) = 0.3*x. 0.3*3 is 0.8999999999999999
        compu_method = create_compu_method([0, 0.3], "0", "3")
        self.assertTrue(compu_method.is_valid_physical_value(0.9))
        self.assertEqual(compu_method.convert_physical_to_internal(0.9), 3)
        self.assertFalse(compu_method.is_valid_physical_value(0.9000000001))

        # f: [3, 10] -> [0, 0.7], f(x) = 0.1*x - 0.3. -0.3 + 0.1*3 is
        # 5.551115123125783e-17
        compu_method = create_compu_method([-0.3, 0.1], "3", "10")
        self.assertTrue(compu_method.is_valid_physical_value(0.0))
        self.assertEqual(compu_method.convert_physical_to_internal(0.0), 3)

        # the limits of open intervals are still excluded
        compu_method = create_compu_method([0, 0.1], "7", "160", IntervalType.OPEN)
        self.assertFalse(compu_method.is_valid_physical_value(0.7))
        compu_method = create_compu_method([0, 0.3], "0", "3", IntervalType.OPEN)
        self.assertFalse(compu_method.is_valid_physical_value(0.9))

    def test_linear_compu_method_negative_denominator(self) -> None:

        def create_compu_method(numerators: list[float],
                                denominators: list[float]) -> LinearCompuMethod:
            return LinearCompuMethod(
                category=CompuCategory.LINEAR,
                compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                    CompuScale(
                        lower_limit=Limit(value_raw="0", value_type=DataType.A_INT32),
                        upper_limit=Limit(value_raw="10", value_type=DataType.A_INT32),
                        compu_rational_coeffs=CompuRationalCoeffs(
                            value_type=DataType.A_INT32,
                            numerators=numerators,
                            denominators=denominators,
                        ),
                        domain_type=DataType.A_INT32,
                        range_type=DataType.A_INT32),
                ]),
                internal_type=DataType.A_INT32,
                physical_type=DataType.A_INT32)

        # f: [0, 10] -> [-10, 0], f(x) = x / -1
        compu_method = create_compu_method([0, 1], [-1])
        assert compu_method.segment.physical_lower_limit is not None
        assert compu_method.segment.physical_upper_limit is not None
        self.assertEqual(compu_method.segment.physical_lower_limit.value_raw, "-10")
        self.assertEqual(compu_method.segment.physical_upper_limit.value_raw, "0")
        self.assertEqual(compu_method.convert_internal_to_physical(5), -5)
        self.assertTrue(compu_method.is_valid_physical_value(-5))
        self.assertFalse(compu_method.is_valid_physical_value(5))
        self.assertEqual(compu_method.convert_physical_to_internal(-5), 5)

        # f: [0, 10] -> [0, 20], f(x) = -2*x / -1
        compu_method = create_compu_method([0, -2], [-1])
        self.assertEqual(compu_method.convert_internal_to_physical(5), 10)
        self.assertTrue(compu_method.is_valid_physical_value(10))
        self.assertFalse(compu_method.is_valid_physical_value(-10))
        self.assertEqual(compu_method.convert_physical_to_internal(10), 5)


class TestScaleLinearCompuMethod(unittest.TestCase):

    def test_scale_linear_compu_method_negative_denominator(self) -> None:

        def create_scale(lower: str, upper: str, numerators: list[float],
                         denominators: list[float]) -> CompuScale:
            return CompuScale(
                lower_limit=Limit(value_raw=lower, value_type=DataType.A_INT32),
                upper_limit=Limit(value_raw=upper, value_type=DataType.A_INT32),
                compu_rational_coeffs=CompuRationalCoeffs(
                    value_type=DataType.A_INT32,
                    numerators=numerators,
                    denominators=denominators,
                ),
                domain_type=DataType.A_INT32,
                range_type=DataType.A_INT32)

        def create_compu_method(scales: list[CompuScale]) -> ScaleLinearCompuMethod:
            return ScaleLinearCompuMethod(
                category=CompuCategory.SCALE_LINEAR,
                compu_internal_to_phys=CompuInternalToPhys(compu_scales=scales),
                internal_type=DataType.A_INT32,
                physical_type=DataType.A_INT32)

        # f(x) = x on [0, 10] and f(x) = -x / -1 on [10, 20]: both
        # segments are increasing, so the function can be inverted
        compu_method = create_compu_method([
            create_scale("0", "10", [0, 1], [1]),
            create_scale("10", "20", [0, -1], [-1]),
        ])
        self.assertEqual(compu_method.convert_internal_to_physical(15), 15)
        self.assertEqual(compu_method.convert_physical_to_internal(15), 15)
        self.assertEqual(compu_method.convert_physical_to_internal(5), 5)

        # f(x) = x on [0, 10] and f(x) = (-20 + x) / -1 on [10, 20]:
        # the function increases and then decreases, so physical
        # values like 5 do not have a unique internal value
        compu_method = create_compu_method([
            create_scale("0", "10", [0, 1], [1]),
            create_scale("10", "20", [-20, 1], [-1]),
        ])
        self.assertEqual(compu_method.convert_internal_to_physical(5), 5)
        self.assertEqual(compu_method.convert_internal_to_physical(15), 5)
        with self.assertRaises(EncodeError):
            compu_method.convert_physical_to_internal(5)

    def test_scale_linear_compu_method_error_messages(self) -> None:
        compu_method = ScaleLinearCompuMethod(
            category=CompuCategory.SCALE_LINEAR,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    lower_limit=Limit(value_raw="0", value_type=DataType.A_INT32),
                    upper_limit=Limit(value_raw="10", value_type=DataType.A_INT32),
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_INT32, numerators=[0, 1], denominators=[1]),
                    domain_type=DataType.A_INT32,
                    range_type=DataType.A_INT32)
            ]),
            internal_type=DataType.A_INT32,
            physical_type=DataType.A_INT32)

        # the error messages name the value that could not be converted
        with self.assertRaisesRegex(EncodeError, "value 25 found"):
            compu_method.convert_physical_to_internal(25)
        with self.assertRaisesRegex(DecodeError, "value 25 found"):
            compu_method.convert_internal_to_physical(25)


class TestCompuCodeCompuMethod(unittest.TestCase):

    def test_compu_code_compu_method(self) -> None:
        compu_method = CompuCodeCompuMethod(
            category=CompuCategory.COMPUCODE,
            compu_internal_to_phys=CompuInternalToPhys(
                prog_code=ProgCode(
                    code_file="nice_computation.java", syntax="JAVA", revision="1.0")),
            compu_phys_to_internal=CompuPhysToInternal(
                prog_code=ProgCode(
                    code_file="nice_inverse_computation.java", syntax="JAVA", revision="1.0")),
            internal_type=DataType.A_FLOAT32,
            physical_type=DataType.A_FLOAT32)

        # COMPUCODE compu methods can only be used from Java projects
        # (i.e., not odxtools)
        with self.assertRaises(DecodeError):
            compu_method.convert_internal_to_physical(1)
        with self.assertRaises(EncodeError):
            compu_method.convert_physical_to_internal(2)


class TestRatFuncCompuMethod(unittest.TestCase):

    def test_rat_func_compu_method(self) -> None:
        compu_method = RatFuncCompuMethod(
            category=CompuCategory.RAT_FUNC,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    lower_limit=Limit(
                        value_raw="2",
                        value_type=DataType.A_FLOAT32,
                        interval_type=IntervalType.CLOSED),
                    upper_limit=Limit(
                        value_raw="3",
                        value_type=DataType.A_FLOAT32,
                        interval_type=IntervalType.CLOSED),
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_FLOAT32,
                        # f(x) = 3.14*(2*x^2 + 4x + 6) / 3.14
                        numerators=[3.14 * 6, 3.14 * 4, 3.14 * 2],
                        denominators=[3.14],
                    ),
                    domain_type=DataType.A_FLOAT32,
                    range_type=DataType.A_FLOAT32),
            ]),
            internal_type=DataType.A_FLOAT32,
            physical_type=DataType.A_FLOAT32)

        phys_val = compu_method.convert_internal_to_physical(2.5)
        assert isinstance(phys_val, float)
        self.assertTrue(abs(phys_val - 28.5) < 1e-5)

        # out of range
        with self.assertRaises(DecodeError):
            compu_method.convert_internal_to_physical(3.01)
        with self.assertRaises(DecodeError):
            compu_method.convert_internal_to_physical(1.99)

        # if the inverse function is not explicitly specified,
        # inversion is not allowed!
        with self.assertRaises(EncodeError):
            compu_method.convert_physical_to_internal(2.5)

    def test_rat_func_compu_method_with_inverse(self) -> None:
        compu_method = RatFuncCompuMethod(
            category=CompuCategory.RAT_FUNC,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    lower_limit=Limit(
                        value_raw="2",
                        value_type=DataType.A_FLOAT32,
                        interval_type=IntervalType.CLOSED),
                    upper_limit=Limit(
                        value_raw="3",
                        value_type=DataType.A_FLOAT32,
                        interval_type=IntervalType.CLOSED),
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_FLOAT32,
                        # f(x) = x^2
                        numerators=[0, 0, 1],
                        denominators=[1],
                    ),
                    domain_type=DataType.A_FLOAT32,
                    range_type=DataType.A_FLOAT32),
            ]),
            compu_phys_to_internal=CompuPhysToInternal(compu_scales=[
                CompuScale(
                    lower_limit=Limit(
                        value_raw="4",
                        value_type=DataType.A_FLOAT32,
                        interval_type=IntervalType.CLOSED),
                    upper_limit=Limit(
                        value_raw="9",
                        value_type=DataType.A_FLOAT32,
                        interval_type=IntervalType.CLOSED),
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_FLOAT32,
                        # first three terms of Taylor expansion of
                        # f(x) = sqrt(x) at evaluation point 1
                        numerators=[2.72 * 3 / 8, 2.72 * 3 / 4, 2.72 * -1 / 8],
                        denominators=[2.72],
                    ),
                    domain_type=DataType.A_FLOAT32,
                    range_type=DataType.A_FLOAT32),
            ]),
            internal_type=DataType.A_FLOAT32,
            physical_type=DataType.A_FLOAT32)

        self.assertEqual(compu_method.convert_internal_to_physical(2), 4)
        self.assertEqual(compu_method.convert_internal_to_physical(2.5), 6.25)
        phys_val = compu_method.convert_internal_to_physical(3)
        assert isinstance(phys_val, float)
        self.assertTrue(abs(phys_val - 9) < 1e-8)

        # note that the inverse values are pretty inaccurate because
        # the Taylor series was cut off quite early.
        int_val = compu_method.convert_physical_to_internal(4)
        assert isinstance(int_val, float)
        self.assertTrue(abs(int_val - 1.375) < 1e-4)
        int_val = compu_method.convert_physical_to_internal(6.25)
        assert isinstance(int_val, float)
        self.assertTrue(abs(int_val - 0.17969) < 1e-4)
        self.assertEqual(compu_method.convert_physical_to_internal(9), -3)

        # ensure that we stay in bounds
        with self.assertRaises(DecodeError):
            compu_method.convert_internal_to_physical(3.99)
        with self.assertRaises(DecodeError):
            compu_method.convert_internal_to_physical(9.01)

    def test_rat_func_compu_method_mixed_types(self) -> None:
        # the internal and the physical values use different data types
        compu_method = RatFuncCompuMethod(
            category=CompuCategory.RAT_FUNC,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_FLOAT64,
                        # f(x) = x/2
                        numerators=[0, 1],
                        denominators=[2],
                    ),
                    domain_type=DataType.A_UINT32,
                    range_type=DataType.A_FLOAT64),
            ]),
            compu_phys_to_internal=CompuPhysToInternal(compu_scales=[
                CompuScale(
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_UINT32,
                        # f(x) = 2*x
                        numerators=[0, 2],
                        denominators=[1],
                    ),
                    domain_type=DataType.A_FLOAT64,
                    range_type=DataType.A_UINT32),
            ]),
            internal_type=DataType.A_UINT32,
            physical_type=DataType.A_FLOAT64)

        self.assertEqual(compu_method.convert_internal_to_physical(25), 12.5)
        self.assertTrue(compu_method.is_valid_physical_value(12.5))
        self.assertEqual(compu_method.convert_physical_to_internal(12.5), 25)

        # if the physical type is an integer, fractional values must
        # still be rejected
        int_compu_method = RatFuncCompuMethod(
            category=CompuCategory.RAT_FUNC,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_INT32,
                        numerators=[0, 1],
                        denominators=[2],
                    ),
                    domain_type=DataType.A_UINT32,
                    range_type=DataType.A_INT32),
            ]),
            compu_phys_to_internal=CompuPhysToInternal(compu_scales=[
                CompuScale(
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_UINT32,
                        numerators=[0, 2],
                        denominators=[1],
                    ),
                    domain_type=DataType.A_INT32,
                    range_type=DataType.A_UINT32),
            ]),
            internal_type=DataType.A_UINT32,
            physical_type=DataType.A_INT32)

        self.assertTrue(int_compu_method.is_valid_physical_value(12))
        self.assertFalse(int_compu_method.is_valid_physical_value(12.5))

    def test_rat_func_compu_method_read_fractional_inverse(self) -> None:
        """The coefficients of the inverse function may be fractional even if
        the internal type is an integer"""
        et_element = ElementTree.fromstring("""
          <COMPU-METHOD>
            <CATEGORY>RAT-FUNC</CATEGORY>
            <COMPU-INTERNAL-TO-PHYS>
              <COMPU-SCALES>
                <COMPU-SCALE>
                  <COMPU-RATIONAL-COEFFS>
                    <COMPU-NUMERATOR>
                      <V>0</V>
                      <V>0.4</V>
                    </COMPU-NUMERATOR>
                  </COMPU-RATIONAL-COEFFS>
                </COMPU-SCALE>
              </COMPU-SCALES>
            </COMPU-INTERNAL-TO-PHYS>
            <COMPU-PHYS-TO-INTERNAL>
              <COMPU-SCALES>
                <COMPU-SCALE>
                  <COMPU-RATIONAL-COEFFS>
                    <COMPU-NUMERATOR>
                      <V>0</V>
                      <V>2.5</V>
                    </COMPU-NUMERATOR>
                  </COMPU-RATIONAL-COEFFS>
                </COMPU-SCALE>
              </COMPU-SCALES>
            </COMPU-PHYS-TO-INTERNAL>
          </COMPU-METHOD>
        """)
        compu_method = create_any_compu_method_from_et(
            et_element,
            OdxDocContext(Version("2.2.0"), doc_frags),
            internal_type=DataType.A_UINT32,
            physical_type=DataType.A_FLOAT64)
        assert isinstance(compu_method, RatFuncCompuMethod)

        self.assertEqual(compu_method.convert_internal_to_physical(5), 2.0)
        self.assertEqual(compu_method.convert_physical_to_internal(2.0), 5)

    def test_rat_func_compu_method_without_denominator(self) -> None:
        # COMPU-DENOMINATOR is optional; without it the function is
        # a polynomial
        compu_method = RatFuncCompuMethod(
            category=CompuCategory.RAT_FUNC,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_FLOAT64,
                        # f(x) = 3*x^2 + 2*x + 1
                        numerators=[1, 2, 3],
                    ),
                    domain_type=DataType.A_FLOAT64,
                    range_type=DataType.A_FLOAT64),
            ]),
            internal_type=DataType.A_FLOAT64,
            physical_type=DataType.A_FLOAT64)

        self.assertEqual(compu_method.convert_internal_to_physical(2.0), 17.0)
        self.assertEqual(compu_method.convert_internal_to_physical(0.5), 2.75)


class TestScaleRatFuncCompuMethod(unittest.TestCase):

    def test_scale_rat_func_compu_method(self) -> None:
        compu_method = ScaleRatFuncCompuMethod(
            category=CompuCategory.SCALE_RAT_FUNC,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    lower_limit=Limit(
                        value_raw="2",
                        value_type=DataType.A_FLOAT32,
                        interval_type=IntervalType.CLOSED),
                    upper_limit=Limit(
                        value_raw="3",
                        value_type=DataType.A_FLOAT32,
                        interval_type=IntervalType.CLOSED),
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_FLOAT32,
                        # f(x) = 3.14*(2*x^2 + 4x + 6) / 3.14
                        numerators=[3.14 * 6, 3.14 * 4, 3.14 * 2],
                        denominators=[3.14],
                    ),
                    domain_type=DataType.A_FLOAT32,
                    range_type=DataType.A_FLOAT32),
            ]),
            internal_type=DataType.A_FLOAT32,
            physical_type=DataType.A_FLOAT32)

        phys_val = compu_method.convert_internal_to_physical(2.5)
        assert isinstance(phys_val, float)
        self.assertTrue(abs(phys_val - 28.5) < 1e-5)

        # out of range
        with self.assertRaises(DecodeError):
            compu_method.convert_internal_to_physical(3.01)
        with self.assertRaises(DecodeError):
            compu_method.convert_internal_to_physical(1.99)

        # if the inverse function is not explicitly specified,
        # inversion is not allowed!
        with self.assertRaises(EncodeError):
            compu_method.convert_physical_to_internal(2.5)

    def test_scale_rat_func_compu_method_with_inverse(self) -> None:
        compu_method = ScaleRatFuncCompuMethod(
            category=CompuCategory.SCALE_RAT_FUNC,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    lower_limit=Limit(
                        value_raw="2",
                        value_type=DataType.A_FLOAT32,
                        interval_type=IntervalType.CLOSED),
                    upper_limit=Limit(
                        value_raw="3",
                        value_type=DataType.A_FLOAT32,
                        interval_type=IntervalType.CLOSED),
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_FLOAT32,
                        # f(x) = x^2
                        numerators=[0, 0, 1],
                        denominators=[1],
                    ),
                    domain_type=DataType.A_FLOAT32,
                    range_type=DataType.A_FLOAT32),
                CompuScale(
                    lower_limit=Limit(
                        value_raw="4",
                        value_type=DataType.A_FLOAT32,
                        interval_type=IntervalType.CLOSED),
                    upper_limit=Limit(
                        value_raw="5",
                        value_type=DataType.A_FLOAT32,
                        interval_type=IntervalType.CLOSED),
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_FLOAT32,
                        # f(x) = 1.38e-23*(3*x + 10)/1.38e-23
                        numerators=[1.38e-23 * 10, 1.38e-23 * 3],
                        denominators=[1.38e-23],
                    ),
                    domain_type=DataType.A_FLOAT32,
                    range_type=DataType.A_FLOAT32),
            ]),
            compu_phys_to_internal=CompuPhysToInternal(compu_scales=[
                CompuScale(
                    lower_limit=Limit(
                        value_raw="4",
                        value_type=DataType.A_FLOAT32,
                        interval_type=IntervalType.CLOSED),
                    upper_limit=Limit(
                        value_raw="9",
                        value_type=DataType.A_FLOAT32,
                        interval_type=IntervalType.CLOSED),
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_FLOAT32,
                        # first three terms of Taylor expansion of
                        # f(x) = sqrt(x) at evaluation point 1
                        numerators=[2.72 * 3 / 8, 2.72 * 3 / 4, 2.72 * -1 / 8],
                        denominators=[2.72],
                    ),
                    domain_type=DataType.A_FLOAT32,
                    range_type=DataType.A_FLOAT32),
                CompuScale(
                    lower_limit=Limit(
                        value_raw="22",
                        value_type=DataType.A_FLOAT32,
                        interval_type=IntervalType.CLOSED),
                    upper_limit=Limit(
                        value_raw="25",
                        value_type=DataType.A_FLOAT32,
                        interval_type=IntervalType.CLOSED),
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_FLOAT32,
                        # f(x) = (x - 10)/3
                        numerators=[-10, 1],
                        denominators=[3],
                    ),
                    domain_type=DataType.A_FLOAT32,
                    range_type=DataType.A_FLOAT32),
            ]),
            internal_type=DataType.A_FLOAT32,
            physical_type=DataType.A_FLOAT32)

        self.assertEqual(compu_method.convert_internal_to_physical(2), 4)
        self.assertEqual(compu_method.convert_internal_to_physical(2.5), 6.25)
        phys_val = compu_method.convert_internal_to_physical(3)
        assert isinstance(phys_val, float)
        self.assertTrue(abs(phys_val - 9) < 1e-8)

        phys_val = compu_method.convert_internal_to_physical(4)
        assert isinstance(phys_val, float)
        self.assertTrue(abs(phys_val - 22) < 1e-8)
        int_val = compu_method.convert_physical_to_internal(22)
        assert isinstance(int_val, float)
        self.assertTrue(abs(int_val - 4) < 1e-8)

        # note that the inverse values are pretty inaccurate because
        # the Taylor series was cut off way quite early.
        int_val = compu_method.convert_physical_to_internal(4)
        assert isinstance(int_val, float)
        self.assertTrue(abs(int_val - 1.375) < 1e-4)
        int_val = compu_method.convert_physical_to_internal(6.25)
        assert isinstance(int_val, float)
        self.assertTrue(abs(int_val - 0.17969) < 1e-4)
        self.assertEqual(compu_method.convert_physical_to_internal(9), -3)

        # make sure that we stay in bounds
        with self.assertRaises(DecodeError):
            compu_method.convert_internal_to_physical(3.99)
        with self.assertRaises(DecodeError):
            compu_method.convert_internal_to_physical(9.01)

    def test_scale_rat_func_compu_method_without_denominator(self) -> None:
        # COMPU-DENOMINATOR is optional; without it the function is
        # a polynomial
        compu_method = ScaleRatFuncCompuMethod(
            category=CompuCategory.SCALE_RAT_FUNC,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    lower_limit=Limit(
                        value_raw="0",
                        value_type=DataType.A_FLOAT64,
                        interval_type=IntervalType.CLOSED),
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_FLOAT64,
                        # f(x) = 3*x^2 + 2*x + 1
                        numerators=[1, 2, 3],
                    ),
                    domain_type=DataType.A_FLOAT64,
                    range_type=DataType.A_FLOAT64),
            ]),
            internal_type=DataType.A_FLOAT64,
            physical_type=DataType.A_FLOAT64)

        self.assertEqual(compu_method.convert_internal_to_physical(2.0), 17.0)
        self.assertEqual(compu_method.convert_internal_to_physical(0.5), 2.75)


class TestTexttableCompuMethod(unittest.TestCase):

    def _make_scales(self) -> list[CompuScale]:
        return [
            CompuScale(
                lower_limit=Limit(value_raw=str(internal), value_type=DataType.A_UINT32),
                upper_limit=Limit(value_raw=str(internal), value_type=DataType.A_UINT32),
                compu_const=CompuConst(vt=physical, data_type=DataType.A_UNICODE2STRING),
                domain_type=DataType.A_UINT32,
                range_type=DataType.A_UNICODE2STRING)
            for internal, physical in [(0, "off"), (1, "on")]
        ]

    def test_internal_default_value(self) -> None:
        # unknown physical values are encoded using the default value
        # of COMPU-PHYS-TO-INTERNAL
        compu_method = TexttableCompuMethod(
            category=CompuCategory.TEXTTABLE,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=self._make_scales()),
            compu_phys_to_internal=CompuPhysToInternal(
                compu_default_value=CompuDefaultValue(v="255", data_type=DataType.A_UINT32)),
            internal_type=DataType.A_UINT32,
            physical_type=DataType.A_UNICODE2STRING,
        )

        self.assertTrue(compu_method.is_valid_physical_value("on"))
        self.assertTrue(compu_method.is_valid_physical_value("unknown"))
        self.assertEqual(compu_method.convert_physical_to_internal("unknown"), 255)

        self.assertTrue(compu_method.is_valid_internal_value(1))
        self.assertFalse(compu_method.is_valid_internal_value(7))
        self.assertRaises(DecodeError, compu_method.convert_internal_to_physical, 7)

    def test_physical_default_value(self) -> None:
        # unknown internal values are decoded using the default value
        # of COMPU-INTERNAL-TO-PHYS
        compu_method = TexttableCompuMethod(
            category=CompuCategory.TEXTTABLE,
            compu_internal_to_phys=CompuInternalToPhys(
                compu_scales=self._make_scales(),
                compu_default_value=CompuDefaultValue(
                    vt="unknown", data_type=DataType.A_UNICODE2STRING)),
            internal_type=DataType.A_UINT32,
            physical_type=DataType.A_UNICODE2STRING,
        )

        self.assertTrue(compu_method.is_valid_internal_value(1))
        self.assertTrue(compu_method.is_valid_internal_value(7))
        self.assertEqual(compu_method.convert_internal_to_physical(7), "unknown")

        self.assertTrue(compu_method.is_valid_physical_value("on"))
        self.assertFalse(compu_method.is_valid_physical_value("bogus"))
        self.assertRaises(EncodeError, compu_method.convert_physical_to_internal, "bogus")

    def test_decoding_scale_without_value(self) -> None:
        # a COMPU-CONST without V or VT cannot be decoded; this is a
        # decoding error, not an encoding one
        scales = self._make_scales()
        scales.append(
            CompuScale(
                lower_limit=Limit(value_raw="2", value_type=DataType.A_UINT32),
                upper_limit=Limit(value_raw="2", value_type=DataType.A_UINT32),
                compu_const=CompuConst(data_type=DataType.A_UNICODE2STRING),
                domain_type=DataType.A_UINT32,
                range_type=DataType.A_UNICODE2STRING))
        compu_method = TexttableCompuMethod(
            category=CompuCategory.TEXTTABLE,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=scales),
            internal_type=DataType.A_UINT32,
            physical_type=DataType.A_UNICODE2STRING,
        )

        self.assertEqual(compu_method.convert_internal_to_physical(1), "on")
        with self.assertRaises(DecodeError) as ctx:
            compu_method.convert_internal_to_physical(2)
        self.assertNotIsInstance(ctx.exception, EncodeError)

    def test_encode_respects_interval_types(self) -> None:
        # without a COMPU-INVERSE-VALUE, a texttable must encode a
        # value which the scale applies to. The value of an open limit
        # is not part of the scale.
        def limit(value: str | None, interval_type: IntervalType) -> Limit:
            return Limit(value_raw=value, value_type=DataType.A_INT32, interval_type=interval_type)

        intervals = [
            # (-inf, 0)
            (limit(None, IntervalType.INFINITE), limit("0", IntervalType.OPEN), "negative"),
            # [0, 0]
            (limit("0", IntervalType.CLOSED), limit("0", IntervalType.CLOSED), "zero"),
            # (0, 100]
            (limit("0", IntervalType.OPEN), limit("100", IntervalType.CLOSED), "low"),
            # (100, 200)
            (limit("100", IntervalType.OPEN), limit("200", IntervalType.OPEN), "high"),
            # [200, inf)
            (limit("200", IntervalType.CLOSED), limit(None, IntervalType.INFINITE), "very high"),
        ]
        scales = [
            CompuScale(
                lower_limit=lower_limit,
                upper_limit=upper_limit,
                compu_const=CompuConst(vt=physical, data_type=DataType.A_UNICODE2STRING),
                domain_type=DataType.A_INT32,
                range_type=DataType.A_UNICODE2STRING)
            for lower_limit, upper_limit, physical in intervals
        ]
        compu_method = TexttableCompuMethod(
            category=CompuCategory.TEXTTABLE,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=scales),
            internal_type=DataType.A_INT32,
            physical_type=DataType.A_UNICODE2STRING,
        )

        for physical, internal in [("negative", -1), ("zero", 0), ("low", 1), ("high", 101),
                                   ("very high", 200)]:
            self.assertEqual(compu_method.convert_physical_to_internal(physical), internal)
            self.assertEqual(compu_method.convert_internal_to_physical(internal), physical)

    def test_encode_without_a_value(self) -> None:
        # an integer scale (0, 1) does not contain any value, and a
        # scale (-inf, inf) does not say which value to use
        def limit(value: str | None, interval_type: IntervalType) -> Limit:
            return Limit(value_raw=value, value_type=DataType.A_INT32, interval_type=interval_type)

        intervals = [
            (limit("0", IntervalType.OPEN), limit("1", IntervalType.OPEN), "empty"),
            (limit(None, IntervalType.INFINITE), limit(None, IntervalType.INFINITE), "any"),
        ]
        scales = [
            CompuScale(
                lower_limit=lower_limit,
                upper_limit=upper_limit,
                compu_const=CompuConst(vt=physical, data_type=DataType.A_UNICODE2STRING),
                domain_type=DataType.A_INT32,
                range_type=DataType.A_UNICODE2STRING)
            for lower_limit, upper_limit, physical in intervals
        ]
        compu_method = TexttableCompuMethod(
            category=CompuCategory.TEXTTABLE,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=scales),
            internal_type=DataType.A_INT32,
            physical_type=DataType.A_UNICODE2STRING,
        )

        for physical in ["empty", "any", "unknown"]:
            with self.assertRaises(EncodeError):
                compu_method.convert_physical_to_internal(physical)

        # in non-strict mode, None is returned if no value can be found
        with patch("odxtools.exceptions.strict_mode", False):
            self.assertIsNone(compu_method.convert_physical_to_internal("any"))
            self.assertIsNone(compu_method.convert_physical_to_internal("unknown"))


class TestTabIntpCompuMethod(unittest.TestCase):

    def setUp(self) -> None:
        """Prepares the jinja environment and the sample tab-intp compumethod"""

        def _get_jinja_environment() -> jinja2.environment.Environment:
            __module_filename = inspect.getsourcefile(odxtools)
            assert isinstance(__module_filename, str)
            templates_dir = os.path.sep.join([os.path.dirname(__module_filename), "templates"])

            jinja_env = jinja2.Environment(loader=jinja2.FileSystemLoader(templates_dir))

            # allows putting XML attributes on a separate line while it is
            # collapsed with the previous line in the rendering
            jinja_env.filters["odxtools_collapse_xml_attribute"] = (lambda x: " " + x.strip()
                                                                    if x.strip() else "")

            jinja_env.globals["getattr"] = getattr
            jinja_env.globals["hasattr"] = hasattr
            return jinja_env

        self.jinja_env = _get_jinja_environment()

        self.tab_intp_compumethod = TabIntpCompuMethod(
            category=CompuCategory.TAB_INTP,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    lower_limit=Limit(value_raw="0", value_type=DataType.A_INT32),
                    compu_const=CompuConst(v="-1", data_type=DataType.A_INT32),
                    domain_type=DataType.A_INT32,
                    range_type=DataType.A_INT32),
                CompuScale(
                    lower_limit=Limit(value_raw="10", value_type=DataType.A_INT32),
                    compu_const=CompuConst(v="1", data_type=DataType.A_INT32),
                    domain_type=DataType.A_INT32,
                    range_type=DataType.A_INT32),
                CompuScale(
                    lower_limit=Limit(value_raw="30", value_type=DataType.A_INT32),
                    compu_const=CompuConst(v="2", data_type=DataType.A_INT32),
                    domain_type=DataType.A_INT32,
                    range_type=DataType.A_INT32),
            ]),
            internal_type=DataType.A_INT32,
            physical_type=DataType.A_FLOAT32,
        )

        self.tab_intp_compumethod_xml = f"""
        <COMPU-METHOD>
            <CATEGORY>TAB-INTP</CATEGORY>
            <COMPU-INTERNAL-TO-PHYS>
                <COMPU-SCALES>
                    <COMPU-SCALE>
                        <LOWER-LIMIT>{self.tab_intp_compumethod.internal_points[0]}</LOWER-LIMIT>
                        <COMPU-CONST>
                            <V>{self.tab_intp_compumethod.physical_points[0]}</V>
                        </COMPU-CONST>
                    </COMPU-SCALE>
                    <COMPU-SCALE>
                        <LOWER-LIMIT>{self.tab_intp_compumethod.internal_points[1]}</LOWER-LIMIT>
                        <COMPU-CONST>
                            <V>{self.tab_intp_compumethod.physical_points[1]}</V>
                        </COMPU-CONST>
                    </COMPU-SCALE>
                    <COMPU-SCALE>
                        <LOWER-LIMIT>{self.tab_intp_compumethod.internal_points[2]}</LOWER-LIMIT>
                        <COMPU-CONST>
                            <V>{self.tab_intp_compumethod.physical_points[2]}</V>
                        </COMPU-CONST>
                    </COMPU-SCALE>
                </COMPU-SCALES>
            </COMPU-INTERNAL-TO-PHYS>
        </COMPU-METHOD>
        """

    def test_tabintp_conversion_error_types(self) -> None:
        method = self.tab_intp_compumethod
        # values of the wrong type are rejected with an error that
        # matches the direction of the conversion
        with self.assertRaises(DecodeError) as decode_ctx:
            method.convert_internal_to_physical("abc")
        self.assertNotIsInstance(decode_ctx.exception, EncodeError)
        with self.assertRaises(EncodeError) as encode_ctx:
            method.convert_physical_to_internal("abc")
        self.assertNotIsInstance(encode_ctx.exception, DecodeError)

    def test_tabintp_convert_type_int_float(self) -> None:
        method = self.tab_intp_compumethod

        for internal, physical in [
            (0, -1),
            (2, -0.6),
            (3, -0.4),
            (5, 0),
            (10, 1),
            (20, 1.5),
            (25, 1.75),
            (30, 2),
        ]:
            self.assertTrue(method.is_valid_internal_value(internal))
            self.assertTrue(method.is_valid_physical_value(physical))
            self.assertEqual(method.convert_internal_to_physical(internal), physical)
            self.assertEqual(method.convert_physical_to_internal(physical), internal)

        self.assertRaises(DecodeError, method.convert_internal_to_physical, -2)
        self.assertRaises(DecodeError, method.convert_internal_to_physical, 31)
        self.assertRaises(EncodeError, method.convert_physical_to_internal, -2)
        self.assertRaises(EncodeError, method.convert_physical_to_internal, 2.1)

    @staticmethod
    def _create_tab_intp_compumethod(points: list[tuple[int, int]],
                                     physical_type: DataType = DataType.A_FLOAT32
                                    ) -> TabIntpCompuMethod:
        return TabIntpCompuMethod(
            category=CompuCategory.TAB_INTP,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    lower_limit=Limit(value_raw=str(internal), value_type=DataType.A_INT32),
                    compu_const=CompuConst(v=str(physical), data_type=DataType.A_INT32),
                    domain_type=DataType.A_INT32,
                    range_type=DataType.A_INT32) for internal, physical in points
            ]),
            internal_type=DataType.A_INT32,
            physical_type=physical_type,
        )

    def test_tabintp_decreasing_physical_points(self) -> None:
        # table with a negative slope, e.g., the characteristic curve
        # of an NTC temperature sensor
        method = self._create_tab_intp_compumethod([(0, 120), (100, 40), (200, -40)])

        for internal, physical in [
            (0, 120),
            (50, 80),
            (100, 40),
            (150, 0),
            (200, -40),
        ]:
            self.assertTrue(method.is_valid_internal_value(internal))
            self.assertTrue(method.is_valid_physical_value(physical))
            self.assertEqual(method.convert_internal_to_physical(internal), physical)
            self.assertEqual(method.convert_physical_to_internal(physical), internal)

        self.assertRaises(EncodeError, method.convert_physical_to_internal, -41)
        self.assertRaises(EncodeError, method.convert_physical_to_internal, 121)

    def test_tabintp_non_monotonic_physical_points(self) -> None:
        # the first matching interval is used for values which occur
        # more than once
        method = self._create_tab_intp_compumethod([(0, 10), (10, 0), (20, 10)])

        self.assertEqual(method.convert_internal_to_physical(5), 5)
        self.assertEqual(method.convert_internal_to_physical(15), 5)
        self.assertEqual(method.convert_physical_to_internal(10), 0)
        self.assertEqual(method.convert_physical_to_internal(5), 5)
        self.assertEqual(method.convert_physical_to_internal(0), 10)

    def test_tabintp_identical_consecutive_points(self) -> None:
        # the physical value does not change on the first segment
        method = self._create_tab_intp_compumethod([(0, -40), (10, -40), (20, 120)])

        self.assertEqual(method.convert_internal_to_physical(5), -40)
        self.assertEqual(method.convert_physical_to_internal(-40), 0)
        self.assertEqual(method.convert_physical_to_internal(40), 15)

        # the internal value does not change on the first segment
        method = self._create_tab_intp_compumethod([(0, 1), (0, 5), (10, 15)])

        self.assertEqual(method.convert_internal_to_physical(0), 1)
        self.assertEqual(method.convert_internal_to_physical(5), 10)
        self.assertEqual(method.convert_physical_to_internal(15), 10)

    def test_tabintp_rounds_to_integer_types(self) -> None:
        # 0..1000 raw counts correspond to 0..10 V
        method = TabIntpCompuMethod(
            category=CompuCategory.TAB_INTP,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    lower_limit=Limit(value_raw=str(internal), value_type=DataType.A_UINT32),
                    compu_const=CompuConst(v=str(physical), data_type=DataType.A_FLOAT64),
                    domain_type=DataType.A_UINT32,
                    range_type=DataType.A_FLOAT64)
                for internal, physical in [(0, 0.0), (1000, 10.0)]
            ]),
            internal_type=DataType.A_UINT32,
            physical_type=DataType.A_FLOAT64,
        )

        # the interpolated internal value for 2.01 V is
        # 200.99999999999997, which must not be truncated to 200
        self.assertEqual(method.convert_physical_to_internal(2.01), 201)
        self.assertEqual(method.convert_physical_to_internal(8.03), 803)
        for internal in range(1001):
            physical = method.convert_internal_to_physical(internal)
            self.assertEqual(method.convert_physical_to_internal(physical), internal)

        # integer physical values are rounded as well
        method = self._create_tab_intp_compumethod([(0, 0), (10, 3)], DataType.A_INT32)
        self.assertEqual(method.convert_internal_to_physical(9), 3)
        method = self._create_tab_intp_compumethod([(0, 0), (10, -3)], DataType.A_INT32)
        self.assertEqual(method.convert_internal_to_physical(9), -3)

    def test_read_odx(self) -> None:
        expected = self.tab_intp_compumethod

        et_element = ElementTree.fromstring(self.tab_intp_compumethod_xml)
        actual = create_any_compu_method_from_et(
            et_element,
            OdxDocContext(Version("2.2.0"), doc_frags),
            internal_type=expected.internal_type,
            physical_type=expected.physical_type)
        self.assertIsInstance(actual, TabIntpCompuMethod)
        assert isinstance(expected, TabIntpCompuMethod)
        assert isinstance(actual, TabIntpCompuMethod)
        self.assertEqual(expected.physical_type, actual.physical_type)
        self.assertEqual(expected.internal_type, actual.internal_type)
        self.assertEqual(expected.internal_points, actual.internal_points)
        self.assertEqual(expected.physical_points, actual.physical_points)

    def test_write_odx(self) -> None:
        dlc_tpl = self.jinja_env.get_template("macros/printCompuMethod.xml.jinja2")
        module = dlc_tpl.make_module()

        actual_xml = module.printCompuMethod(  # type: ignore[attr-defined]
            self.tab_intp_compumethod)

        expected_xml = self.tab_intp_compumethod_xml

        # We ignore spaces
        def remove_spaces(string: str) -> str:
            return "".join(string.split())

        self.assertEqual(remove_spaces(actual_xml), remove_spaces(expected_xml))


if __name__ == "__main__":
    unittest.main()
